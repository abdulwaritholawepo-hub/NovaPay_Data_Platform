
from datetime import datetime, date

from transform.customer_transformer_helper import (
    calculate_account_tenure,
    get_wallet_segment,
    get_risk_details,
    get_customer_initials,
    get_full_name,
    get_customer_age_details,
    get_email_domain,
    clean_transform_value,
    COLUMN_ORDER,
    MISSING_VALUES,
    INVALID_CUSTOMER_ID,
    INVALID_ACCOUNT_NUMBER,
    INVALID_ACCOUNT_DATE,
)

from extract_response_validator.customer_response_validator import (
    customer_response_validator
)

import logging
from config import logging_config

logger = logging.getLogger(__name__)


def transform_customers(customer_data=None):
    logger.info("START | Customer transformation started")

    # Validate input
    if customer_data is not None and not isinstance(customer_data, list):
        raise TypeError("customer_data must be a list or None")

    logger.info("VALIDATION | Starting customer response validation")

    try:
        validated_customers = customer_response_validator(
            data=customer_data
        )
    except Exception:
        logger.exception(
            "VALIDATION | Customer response validation failed"
        )
        raise

    if not isinstance(validated_customers, list):
        raise TypeError(
            "Customer response validator must return a list"
        )

    logger.info(
        "VALIDATION | Customer response validation completed | records=%d",
        len(validated_customers)
    )

    transform_customers_list = []

    seen_customer_ids = set()
    seen_emails = set()
    seen_account_numbers = set()

    total_records = 0
    successful_records = 0
    skipped_records = 0
    duplicate_customer_ids = 0
    duplicate_account_numbers = 0
    duplicate_emails = 0

    # Field-level quality issue counters
    field_quality_issues = {}

    # One reference date for account tenure calculations
    reference_date = date.today()

    for customer in validated_customers:

        if not isinstance(customer, dict):
            raise TypeError(
                "Each validated customer record must be a dictionary"
            )

        customer_dict = {}
        failure_flag = False
        total_records += 1

        logger.info(
            "RECORD TRANSFORMATION | Transforming record=%d",
            total_records
        )

        for key, value in customer.items():
            try:
                customer_dict[key] = clean_transform_value(
                    key=key,
                    val=value,
                    missing_values=MISSING_VALUES,
                )

            except ValueError as error:
                logger.warning(
                    "ERROR | Skipping record=%d | customer_id=%s | "
                    "field=%s | reason=%s",
                    total_records,
                    customer.get("customer_id"),
                    key,
                    error
                )

                failure_flag = True
                break

            except Exception:
                logger.exception(
                    "UNEXPECTED ERROR | record=%d | customer_id=%s | "
                    "field=%s",
                    total_records,
                    customer.get("customer_id"),
                    key
                )
                raise

        if failure_flag:
            skipped_records += 1
            continue

        customer_id = customer_dict.get("customer_id")
        first_name = customer_dict.get("first_name")
        last_name = customer_dict.get("last_name")
        phone_number = customer_dict.get("phone_number")
        email = customer_dict.get("email")
        account_number = customer_dict.get("account_number")
        created_at = customer_dict.get("created_at")
        date_of_birth = customer_dict.get("date_of_birth")
        gender = customer_dict.get("gender")
        wallet_balance = customer_dict.get("wallet_balance")
        account_status = customer_dict.get("account_status")

        # -------------------------------------------------
        # ESSENTIAL-FIELD VALIDATION
        # -------------------------------------------------

        if customer_id == INVALID_CUSTOMER_ID or customer_id is None:
            logger.warning(
                "VALIDATION | Skipping record=%d | customer_id=%s | "
                "invalid/missing customer_id",
                total_records,
                customer_id
            )
            skipped_records += 1
            continue

        if first_name is None or not first_name:
            logger.warning(
                "VALIDATION | Skipping record=%d | customer_id=%s | "
                "invalid/missing first_name",
                total_records,
                customer_id
            )
            skipped_records += 1
            continue

        if last_name is None or not last_name:
            logger.warning(
                "VALIDATION | Skipping record=%d | customer_id=%s | "
                "invalid/missing last_name",
                total_records,
                customer_id
            )
            skipped_records += 1
            continue

        if account_number == INVALID_ACCOUNT_NUMBER or account_number is None:
            logger.warning(
                "VALIDATION | Skipping record=%d | customer_id=%s | "
                "invalid/missing account_number",
                total_records,
                customer_id
            )
            skipped_records += 1
            continue

        if created_at is None:
            logger.warning(
                "VALIDATION | Skipping record=%d | customer_id=%s | "
                "invalid/missing created_at",
                total_records,
                customer_id
            )
            skipped_records += 1
            continue

        if not isinstance(created_at, datetime):
            logger.warning(
                "VALIDATION | Skipping record=%d | customer_id=%s | "
                "invalid created_at type",
                total_records,
                customer_id
            )
            skipped_records += 1
            continue

        if account_status is None or account_status == "Unknown":
            logger.warning(
                "VALIDATION | Skipping record=%d | customer_id=%s | "
                "invalid/missing account_status",
                total_records,
                customer_id
            )
            skipped_records += 1
            continue

        # -------------------------------------------------
        # OPTIONAL-FIELD QUALITY TRACKING
        # -------------------------------------------------

        optional_fields = [
            "phone_number",
            "email",
            "date_of_birth",
            "gender",
            "wallet_balance",
        ]

        for field in optional_fields:

            if customer_dict.get(field) is None:

                field_quality_issues[field] = (
                    field_quality_issues.get(field, 0) + 1
                )

                logger.warning(
                    "DATA QUALITY | customer_id=%s | "
                    "field=%s | missing or invalid value",
                    customer_id,
                    field
                )

        # -------------------------------------------------
        # ACCOUNT TENURE CALCULATION
        # -------------------------------------------------

        (
            customer_dict["account_tenure_days"],
            customer_dict["customer_lifetime_stage"]
        ) = calculate_account_tenure(
            customer_dict["created_at"],
            customer_dict["date_of_birth"],
            reference_date=reference_date
        )

        account_tenure_days = customer_dict.get(
            "account_tenure_days"
        )

        customer_lifetime_stage = customer_dict.get(
            "customer_lifetime_stage"
        )

        if account_tenure_days == INVALID_ACCOUNT_DATE:
            logger.warning(
                "VALIDATION | Skipping record=%d | customer_id=%s | "
                "invalid account_tenure_days",
                total_records,
                customer_id
            )
            skipped_records += 1
            continue

        # -------------------------------------------------
        # DUPLICATE CUSTOMER ID DETECTION
        # -------------------------------------------------

        if customer_id in seen_customer_ids:
            logger.warning(
                "DUPLICATE DETECTION | Skipping record=%d | "
                "duplicate customer_id=%s",
                total_records,
                customer_id
            )
            skipped_records += 1
            duplicate_customer_ids += 1
            continue

        # -------------------------------------------------
        # DUPLICATE ACCOUNT NUMBER DETECTION
        # -------------------------------------------------

        if account_number in seen_account_numbers:
            logger.warning(
                "DUPLICATE DETECTION | Skipping record=%d | "
                "duplicate account_number=%s",
                total_records,
                account_number
            )
            skipped_records += 1
            duplicate_account_numbers += 1
            continue

        # -------------------------------------------------
        # DUPLICATE EMAIL DETECTION
        # -------------------------------------------------

        if email is None:
            # Missing emails are not duplicates.
            customer_dict["duplicate_email"] = None

        elif email in seen_emails:
            logger.warning(
                "DUPLICATE DETECTION | Retaining record=%d | "
                "duplicate email=%s",
                total_records,
                email
            )
            customer_dict["duplicate_email"] = "Duplicate"
            duplicate_emails += 1

        else:
            customer_dict["duplicate_email"] = "Unique"

        # -------------------------------------------------
        # REGISTER IDENTIFIERS AFTER VALIDATION
        # -------------------------------------------------

        seen_customer_ids.add(customer_id)
        seen_account_numbers.add(account_number)

        if email is not None:
            seen_emails.add(email)

        # -------------------------------------------------
        # DERIVED CUSTOMER ATTRIBUTES
        # -------------------------------------------------

        customer_dict["full_name"] = get_full_name(
            customer_dict["first_name"],
            customer_dict["last_name"]
        )

        customer_dict["customer_initials"] = get_customer_initials(
            customer_dict["first_name"],
            customer_dict["last_name"]
        )

        customer_dict["email_domain"] = get_email_domain(
            customer_dict["email"]
        )

        (
            customer_dict["age"],
            customer_dict["is_adult"],
            customer_dict["eligibility"],
            customer_dict["customer_segment"],
        ) = get_customer_age_details(
            customer_dict["date_of_birth"]
        )

        customer_dict["wallet_segment"] = get_wallet_segment(
            customer_dict["wallet_balance"]
        )

        (
            customer_dict["risk_level"],
            customer_dict["risk_flag"]
        ) = get_risk_details(
            customer_dict["account_status"],
            customer_dict["wallet_balance"]
        )

        # -------------------------------------------------
        # ORDER CUSTOMER COLUMNS
        # -------------------------------------------------

        ordered_customer = {
            column: customer_dict.get(column)
            for column in COLUMN_ORDER
        }

        successful_records += 1
        transform_customers_list.append(ordered_customer)

    # -----------------------------------------------------
    # TRANSFORMATION SUMMARY
    # -----------------------------------------------------

    logger.info(
        "SUMMARY | Transformation completed | "
        "total=%d | successful=%d | skipped=%d | "
        "duplicate_customer_ids=%d | duplicate_account_numbers=%d | "
        "duplicate_emails=%d",
        total_records,
        successful_records,
        skipped_records,
        duplicate_customer_ids,
        duplicate_account_numbers,
        duplicate_emails
    )

    # Field-level quality summary
    for field, issue_count in field_quality_issues.items():
        logger.warning(
            "DATA QUALITY SUMMARY | field=%s | issues=%d",
            field,
            issue_count
        )

    return transform_customers_list
