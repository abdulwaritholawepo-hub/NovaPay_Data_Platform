from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def record_customer_event_failure(analytics_engine, customer_id, event_id,
                                  event_sequence, error_category, error_message):
    if not analytics_engine:
        raise ValueError("analytics_engine must be provided.")

    if isinstance(customer_id, bool):
        raise TypeError("customer_id must be an integer.")
    if not isinstance(customer_id, int):
        raise TypeError("customer_id must be an integer.")
    if customer_id <= 0:
        raise ValueError("customer_id must be a positive integer.")

    if isinstance(event_id, bool):
        raise TypeError("event_id must be an integer.")
    if not isinstance(event_id, int):
        raise TypeError("event_id must be an integer.")
    if event_id <= 0:
        raise ValueError("event_id must be a positive integer.")

    if isinstance(event_sequence, bool):
        raise TypeError("event_sequence must be an integer.")
    if not isinstance(event_sequence, int):
        raise TypeError("event_sequence must be an integer.")
    if event_sequence <= 0:
        raise ValueError("event_sequence must be a positive integer.")

    if not isinstance(error_category, str):
        raise TypeError("error_category must be a string.")
    if isinstance(error_category, str):
        error_category = error_category.strip()
    if not error_category:
        raise ValueError(
            "error_category cannot be empty or contain only whitespace.")

    if not isinstance(error_message, str):
        raise TypeError("error_message must be a string.")
    if isinstance(error_message, str):
        error_message = error_message.strip()
    if not error_message:
        raise ValueError(
            "error_message cannot be empty or contain only whitespace.")
    try:
        with analytics_engine.begin() as conn:
            check_event_id_exist = conn.execute(text("""
            select event_id
            from gold.customer_event_failure_log
            where event_id = :event_id

            """), {"event_id": event_id}).mappings().all()
            sysutcdatetime = conn.execute(text("""
                            select sysutcdatetime()
            
            """)).scalar_one()
            insert = {
                "customer_id": customer_id,
                "event_id": event_id,
                "event_sequence": event_sequence,
                "error_category": error_category,
                "error_message": error_message,
                "retry_count": 0,
                "resolution_status": "OPEN",
                "first_failed_at": sysutcdatetime,
                "last_failed_at": sysutcdatetime

            }
            if check_event_id_exist:
                return "Failure record already exists for this event_id. No new record was inserted."
            else:

                conn.execute(
                    text("""
                            INSERT INTO gold.customer_event_failure_log(
                            customer_id,
                            event_id,
                            event_sequence,
                            error_category,
                            error_message,
                            retry_count,
                            first_failed_at,
                            last_failed_at,
                            resolution_status
                            
                            )
                            values(
                            :customer_id,
                            :event_id,
                            :event_sequence,
                            :error_category,
                            :error_message,
                            :retry_count,
                            :first_failed_at,
                            :last_failed_at,
                            :resolution_status
                            
                            )
                        
                        """), insert
                )
        return "Customer event failure successfully recorded."
    except IntegrityError:
        with analytics_engine.begin() as conn:
            check_event_id_exist = conn.execute(text("""
            select event_id
            from gold.customer_event_failure_log
            where event_id = :event_id
            
            """), {"event_id": event_id}).mappings().all()
            if check_event_id_exist:
                return "Failure record already exists for this event_id. No new record was inserted."
            else:
                raise


def record_customer_event_retry(analytics_engine, event_id):
    if not analytics_engine:
        raise ValueError("analytics_engine must be provided.")
    if isinstance(event_id, bool):
        raise TypeError("event_id must be an integer.")
    if not isinstance(event_id, int):
        raise TypeError("event_id must be an integer.")
    if event_id <= 0:
        raise ValueError("event_id must be a positive integer.")
    
    with analytics_engine.begin() as conn:
        check_event_id_exist = conn.execute(text("""

            select event_id,retry_count,resolution_status
            from gold.customer_event_failure_log WITH (UPDLOCK,HOLDLOCK)
            where event_id = :event_id

            """), {"event_id": event_id}).first()
        if not check_event_id_exist:
            raise ValueError(
                "No failure record found for the supplied event_id.")
        if check_event_id_exist.resolution_status != "OPEN":
            raise ValueError(
                "Retry cannot be started because the customer event is not in OPEN status.")
        else:
            if check_event_id_exist.retry_count >= 3:
                raise ValueError(
                    "Maximum automatic retry limit of 3 attempts has been reached for this customer event.")
        attempted_at = conn.execute(text("""
                            select sysutcdatetime()
            
            """)).scalar_one()
       
        attempt_number = 1 + check_event_id_exist.retry_count
        
        retry_history_record = {
            "event_id": check_event_id_exist.event_id,
            "attempt_number": attempt_number,
            "attempted_at": attempted_at,
            "retry_outcome": "IN_PROGRESS",
            "error_category": None,
            "error_message": None
            }
        insert_failure_history =conn.execute(text("""
            INSERT INTO gold.customer_event_retry_history(
            event_id,
            attempt_number,
            attempted_at,
            retry_outcome,
            error_category,
            error_message
            )
            VALUES(
            :event_id,
            :attempt_number,
            :attempted_at,
            :retry_outcome,
            :error_category,
            :error_message
            )
        """), retry_history_record)
        rowcount_failure_history = insert_failure_history.rowcount
        if rowcount_failure_history != 1:
            raise RuntimeError(
                "Failed to insert the retry history record when starting a retry. Expected exactly one row to be inserted. The transaction will be rolled back.")
        update_query = text("""
            update gold.customer_event_failure_log
            set retry_count = :attempt_number,
                resolution_status ='RETRYING'
            where event_id = :event_id
        """)
        update_rowcount = conn.execute(update_query, {
        "attempt_number": retry_history_record.get("attempt_number"),
            "event_id": retry_history_record.get("event_id")
            }).rowcount
        if update_rowcount != 1:
            raise RuntimeError(
                "Failed to update the customer event failure record when starting a retry. "
                "Expected exactly one row to be updated, but the operation did not affect "
                "exactly one row. The transaction will be rolled back."
            )
    return attempt_number


def complete_customer_event_retry(analytics_engine, event_id, attempt_number,
                                   retry_outcome, error_category=None, 
                                   error_message=None,
                                   final_attempt = False):
    if not analytics_engine:
        raise ValueError("analytics_engine must be provided.")
    
    if isinstance(event_id, bool):
        raise TypeError("event_id must be an integer.")
    if not isinstance(event_id, int):
        raise TypeError("event_id must be an integer.")
    if event_id <= 0:
        raise ValueError("event_id must be a positive integer.")

    if isinstance(attempt_number, bool):
        raise TypeError("attempt number must be an integer.")
    if not isinstance(attempt_number, int):
        raise TypeError("attempt number must be an integer.")
    if attempt_number <= 0:
        raise ValueError("attempt number must be a positive integer.")

    if not isinstance(retry_outcome, str):
        raise TypeError("invalid datatype: can not be non string")
    retry_outcome = retry_outcome.strip()
    if not retry_outcome:
        raise ValueError(
            "retry outcome cannot be empty or contain only whitespace.")
    retry_outcome = retry_outcome.upper()

    if not isinstance(final_attempt, bool):
        raise TypeError("final attempt must be a bool")

    if retry_outcome != "FAILED" and retry_outcome != "SUCCEEDED":
        raise ValueError("incorrect input")

    if retry_outcome == "FAILED":
        if not isinstance(error_category,str) or not isinstance(error_message, str):
            raise TypeError("Invalid data type, can not be a not string")
        error_category = error_category.strip()
        error_message = error_message.strip()
        
        if not error_category or not error_message:
            raise ValueError(
                "both error category and error message can not be empty")

    if retry_outcome == "SUCCEEDED":
        if error_category is not None or error_message is not None:
            raise ValueError(
                "both error category and error message must be none")
    with analytics_engine.begin() as conn:
        retrieve_failure_record = conn.execute(text("""
            select event_id,retry_count, resolution_status
            from gold.customer_event_failure_log with (UPDLOCK, HOLDLoCK)
            where event_id = :event_id
        """),{"event_id": event_id}).first()
        if not retrieve_failure_record:
            raise ValueError(
                "No failure record found for the supplied event_id.")
        if retrieve_failure_record.resolution_status != "RETRYING":
            raise ValueError(
                "Retry completion rejected because the customer event is not in RETRYING status.")
        if retrieve_failure_record.retry_count != attempt_number:
            raise ValueError(
                "Retry completion rejected because the supplied attempt_number does not match the current retry_count.")

        event_retry_history = conn.execute(text("""
            select event_id, attempt_number, retry_outcome
            from gold.customer_event_retry_history with (UPDLOCK, HOLDLOCK)
            where event_id = :event_id and attempt_number = :attempt_number
        """), {"event_id": event_id,
               "attempt_number": attempt_number}).first()

        if not event_retry_history:
            raise ValueError(
                "No retry history record found for the supplied event_id and attempt_number.")
        if event_retry_history.retry_outcome != "IN_PROGRESS":
            raise ValueError(
                "Retry completion rejected because the specified retry attempt is not in IN_PROGRESS status.")
        update_event_retry_history =conn.execute(text("""
            update gold.customer_event_retry_history
            set retry_outcome = case
                when :retry_outcome = 'FAILED' then 'FAILED'
                else 'SUCCEEDED'
                END,
                error_category = case
                when :retry_outcome = 'FAILED' then :error_category
                else null
                end,
                error_message = case
                when :retry_outcome = 'FAILED' then :error_message
                else null 
                end
            where event_id = :event_id and attempt_number = :attempt_number
        """),
            {"event_id": event_id,
            "attempt_number": attempt_number,
            "retry_outcome": retry_outcome,
            "error_category": error_category,
            "error_message": error_message}).rowcount
        if update_event_retry_history != 1:
            raise RuntimeError("updated rows not equal to one. ")

        update_failure_log = conn.execute(text("""
            update gold.customer_event_failure_log 

            set error_category = case
            when :retry_outcome = 'FAILED' then :error_category 
            else error_category end,
            
            error_message = case 
            when :retry_outcome = 'FAILED' then :error_message 
            else error_message end,
            
            last_failed_at = case
            when :retry_outcome = 'FAILED' then sysutcdatetime() 
            else last_failed_at end,
            
            resolution_status = case
            when :retry_outcome = 'SUCCEEDED' then 'RESOLVED'
            when :final_attempt = 1 then 'FAILED'
            else 'OPEN'
            
            end

            where event_id = :event_id

        """),
            {"event_id": event_id,
            "retry_outcome": retry_outcome,
            "error_category": error_category,
            "error_message": error_message,
            "final_attempt": final_attempt}).rowcount

        if update_failure_log != 1:
            raise RuntimeError("updated row not equal to 1")