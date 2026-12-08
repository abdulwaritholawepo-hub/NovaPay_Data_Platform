from datetime import datetime
from sqlalchemy import text
from sqlalchemy.engine import Connection
def apply_customer_scd2_change(conn, transformed_customer, effective_at,
                               event_type):
    required_customer_attributes = [
        "customer_id",
        "account_number",
        "first_name",
        "last_name",
        "full_name",
        "customer_initials",
        "gender",
        "date_of_birth",
        "age",
        "is_adult",
        "eligibility",
        "customer_segment",
        "phone_number",
        "email_domain",
        "account_status",
        "wallet_balance",
        "wallet_segment",
        "risk_level",
        "risk_flag",
        "created_at",
        "account_tenure_days",
        "customer_lifetime_stage",
    ]

    tracked_attributes = [
    "first_name",
    "last_name",
    "gender",
    "date_of_birth",
    "phone_number",
    "email_domain",
    "account_status",
    "eligibility",
    "customer_segment",
    "wallet_balance",
    "wallet_segment",
    "risk_level",
    "risk_flag",
    "customer_lifetime_stage",
]
    if not isinstance(conn, Connection):
        raise TypeError("conn must be a valid SQLAlchemy Connection object.")
    if not isinstance(transformed_customer, dict):
        raise TypeError("transformed_customer must be a dictionary.")

    if not isinstance(effective_at, datetime):
        raise TypeError("effective_at must be a datetime object.")

    if not isinstance(event_type, str):
        raise TypeError("event_type must be a string.")
    if event_type != "customer_insert" and event_type != "customer_update":
        raise ValueError(
            "event_type must be either 'customer_insert' or 'customer_update'.")
    
    if "customer_id" not in transformed_customer:
        raise ValueError("transformed_customer must contain customer_id.")
    customer_id = transformed_customer["customer_id"]
    if isinstance(customer_id,bool):
        raise TypeError("customer_id must be an integer, not a boolean.")
    if not isinstance(customer_id, int):
        raise TypeError("customer_id must be an integer.")
    if customer_id <= 0:
        raise ValueError("customer_id must be greater than zero.")
    current_customer_records = conn.execute(text("""
        select *
        from gold.dim_customer with (UPDLOCK, HOLDLOCK)
        where customer_id = :customer_id and is_current = 1
"""), {"customer_id": customer_id}).mappings().all()

    if len(current_customer_records) > 1:
        raise RuntimeError(
            f"Multiple current Gold records found for customer_id {customer_id}."
        )
    if event_type == "customer_insert" and len(current_customer_records) == 0:
        pass
    if event_type == "customer_insert" and len(current_customer_records) == 1:
        raise ValueError(
            "A current Gold record already exists for this customer_insert event.")
    if event_type == "customer_update" and len(current_customer_records) == 0:
        raise ValueError(
            "No current Gold record exists for this customer_update event.")
    if event_type == "customer_update" and len(current_customer_records) == 1:
        pass

    missing_keys = []
    for key in required_customer_attributes:
        if key not in transformed_customer:
            missing_keys.append(key)
            continue
    if len(missing_keys) >= 1:
        raise ValueError(
            f"transformed_customer is missing required attributes: {missing_keys}"
        )

    if event_type == "customer_insert" and not current_customer_records:
        transformed_customer_effective_at = transformed_customer.copy()
        transformed_customer_effective_at["valid_from"] = effective_at
        columns = ",".join(required_customer_attributes)
        parameters = ",".join(f":{column}"
                              for column in required_customer_attributes)
        conn.execute(text(f"""
            insert into gold.dim_customer(
                {columns},
                valid_from,
                valid_to,
                is_current,
                duplicate_email
            )
            values
            ({parameters},
            :valid_from,
            null,
            1,
            ''
            )
        """), transformed_customer_effective_at)
        return "INSERTED"

    if event_type == "customer_update" and len(current_customer_records) == 1:
        current_customer = current_customer_records[0]
        changed_attributes =[]

        for attribute in tracked_attributes:
            if current_customer.get(attribute) != transformed_customer.get(attribute):
                changed_attributes.append(attribute)
        if not changed_attributes:
            return "UNCHANGED"
        
        update_dim_customer = conn.execute(text("""
            update gold.dim_customer
            set valid_to = :valid_to,
            is_current = 0
            where customer_id = :customer_id and is_current = 1
            
        """), {"customer_id": customer_id,
               "valid_to": effective_at} ).rowcount
        if update_dim_customer != 1:
            raise RuntimeError(
    f"Expected to expire exactly one current Gold record for "
    f"customer_id {customer_id}, but {update_dim_customer} rows were affected."
)       
        insert_transformed_customer = transformed_customer.copy()
        insert_transformed_customer["valid_from"] = effective_at
        columns = ",".join(required_customer_attributes)
        parameters = ",".join(f":{column}"
                    for column in required_customer_attributes)
        conn.execute(text(f"""
            insert into gold.dim_customer(
            {columns},
            valid_from,
            valid_to,
            is_current,
            duplicate_email
            )
            values(
            {parameters},
            :valid_from,
            null,
            1,
            ''
            )

        
        """), insert_transformed_customer)
        return "UPDATED"