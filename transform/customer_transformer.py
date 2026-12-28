import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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
    INVALID_PHONE_NUMBER,
    INVALID_AGE,
    INVALID_EMAIL_ADDRESS

)
from datetime import datetime, date
from extract_response_validator.customer_response_validator import customer_response_validator
import logging
from config import logging_config

logger = logging.getLogger(__name__)

def transform_customers(customer_data=None):
    logger.info("START | Customer transformation started")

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
    logger.info("VALIDATION | Starting customer response validation")


    validated_customers = customer_response_validator(data=customer_data)

    logger.info(
        "VALIDATION | Customer response validation completed | records=%d",
        len(validated_customers)
    )
    
    for customer in validated_customers:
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
                    "ERROR | Skipping record=%d | field=%s | reason=%s",
                    total_records,
                    key,
                    error
                )
                
                failure_flag = True
                break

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


        if customer_id == INVALID_CUSTOMER_ID or customer_id is None:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing customer_id",
                total_records
            )
            skipped_records += 1
            continue

        if first_name  is None or not first_name:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing first_name",
                total_records
            )
            skipped_records += 1
            continue

        if last_name  is None or not last_name:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing last_name",
                total_records
            )
            skipped_records += 1
            continue

        if phone_number is None or phone_number == INVALID_PHONE_NUMBER:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing phone_number",
                total_records
            )
            skipped_records += 1
            continue

        if email is None or email == INVALID_EMAIL_ADDRESS:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing email",
                total_records
            )
            skipped_records += 1
            continue
    
        if account_number == INVALID_ACCOUNT_NUMBER or account_number is None:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing account_number",
                total_records
            )
            skipped_records += 1
            continue

        if created_at is None:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing created_at",
                total_records
            )
            skipped_records += 1
            continue
        if not isinstance(created_at, datetime):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing created_at type",
                total_records
            )
            skipped_records += 1
            continue

        if date_of_birth is None:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing date_of_birth",
                total_records
            )
            skipped_records += 1
            continue
        if not isinstance(date_of_birth, date):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing date_of_birth type date",
                total_records
            )
            skipped_records += 1
            continue
        if isinstance(date_of_birth, datetime):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing date_of_birth type datetime",
                total_records
            )
            skipped_records += 1
            continue

        if gender is None or gender == "Unknown":
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing gender",
                total_records
            )
            skipped_records += 1
            continue

        if wallet_balance is None or wallet_balance < 0:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing wallet_balance",
                total_records
            )
            skipped_records += 1
            continue

        if account_status is None or account_status == "Unknown":
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing account_status",
                total_records
            )
            skipped_records += 1
            continue

        (
            customer_dict["account_tenure_days"],
            customer_dict["customer_lifetime_stage"]
        ) = calculate_account_tenure(
            customer_dict["created_at"],
            customer_dict["date_of_birth"]
        )
        account_tenure_days = customer_dict.get("account_tenure_days")
        customer_lifetime_stage =customer_dict.get("customer_lifetime_stage")
        if account_tenure_days == INVALID_ACCOUNT_DATE:
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing account_tenure_days",
                total_records
            )
            skipped_records += 1
            continue



        if customer_id in seen_customer_ids:
            logger.warning(
                "DUPLICATE DETECTION | Skipping record=%d | duplicate customer_id=%s",
                total_records,
                customer_id
            )
            skipped_records += 1
            duplicate_customer_ids += 1
            continue
        else:
            seen_customer_ids.add(customer_id)

        if account_number in seen_account_numbers:
            logger.warning(
                "DUPLICATE DETECTION | Skipping record=%d | duplicate account_number=%s",
                total_records,
                account_number
            )
            skipped_records += 1
            duplicate_account_numbers += 1
            continue
        else:
            seen_account_numbers.add(account_number)

        if email in seen_emails:
            logger.warning(
                "DUPLICATE DETECTION | Retaining record=%d | duplicate email=%s",
                total_records,
                email
            )
            customer_dict["duplicate_email"] = "Duplicate"
            duplicate_emails += 1
        else:
            seen_emails.add(email)
            customer_dict["duplicate_email"] ="Unique"

        
       


        customer_dict["full_name"] = get_full_name(
            customer_dict["first_name"],customer_dict["last_name"])

        customer_dict["customer_initials"] = get_customer_initials(
        customer_dict["first_name"],customer_dict["last_name"])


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
            customer_dict["wallet_balance"])

        ordered_customer = {
            column: customer_dict.get(column)
            for column in COLUMN_ORDER


        }
        successful_records += 1


        transform_customers_list.append(ordered_customer)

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

    return transform_customers_list

