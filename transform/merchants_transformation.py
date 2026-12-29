import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

import logging

from extract_response_validator.merchants_response_validator import (
    merchants_response_validator
)

from transform.merchant_transformer_helper import (
    MERCHANT_COLUMN_ORDER,
    INVALID_MERCHANT_ID,
    INVALID_ACCOUNT_NUMBER,
    cleaning_key_value,
    transform_email,
    transform_segment,
    transform_location,
    transform_is_active,
    transform_merchant_tenure
)

from config import logging_config

logger = logging.getLogger(__name__)


def transform_merchants(merchant_data=None):

    logger.info("START | Merchant transformation started")

    transformed_merchants_list = []

    seen_merchant_ids = set()
    seen_account_numbers = set()
    seen_emails = set()

    total_records = 0
    successful_records = 0
    skipped_records = 0

    duplicate_merchant_ids = 0
    duplicate_account_numbers = 0
    duplicate_emails = 0

    # Track missing or invalid nullable Gold fields.
    field_quality_issues = {
        "merchant_name": 0,
        "category": 0,
        "segment": 0,
        "email": 0,
        "email_domain": 0,
        "duplicate_email": 0,
        "phone_number": 0,
        "city": 0,
        "state": 0,
        "location": 0,
        "merchant_status": 0,
        "is_active": 0,
        "created_at": 0,
        "merchant_tenure_days": 0,
        "tenure_category": 0
    }

    logger.info(
        "VALIDATION | Starting merchant response validation"
    )

    validated_merchants = merchants_response_validator(
        data=merchant_data
    )

    logger.info(
        "VALIDATION | Merchant response validation completed | records=%d",
        len(validated_merchants)
    )

    for merchant in validated_merchants:

        total_records += 1
        merchant_dict = {}
        failure_flag = False

        logger.info(
            "RECORD TRANSFORMATION | Transforming record=%d",
            total_records
        )

        # Clean every supplied field individually.
        for key, value in merchant.items():

            try:
                merchant_dict[key] = cleaning_key_value(
                    key=key,
                    value=value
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

        # Retrieve cleaned source fields.
        merchant_id = merchant_dict.get("merchant_id")
        merchant_name = merchant_dict.get("merchant_name")
        category = merchant_dict.get("category")
        email = merchant_dict.get("email")
        phone_number = merchant_dict.get("phone_number")
        city = merchant_dict.get("city")
        state = merchant_dict.get("state")
        account_number = merchant_dict.get("account_number")
        merchant_status = merchant_dict.get("merchant_status")
        created_at = merchant_dict.get("created_at")

        # Validate merchant ID.
        if (
            merchant_id is None
            or merchant_id == INVALID_MERCHANT_ID
        ):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing merchant_id",
                total_records
            )
            skipped_records += 1
            continue

        # Validate account number.
        if (
            account_number is None
            or account_number == INVALID_ACCOUNT_NUMBER
        ):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing account_number",
                total_records
            )
            skipped_records += 1
            continue

        # Track duplicate merchant IDs.
        if merchant_id in seen_merchant_ids:

            logger.warning(
                "DUPLICATE DETECTION | Skipping record=%d | duplicate merchant_id=%s",
                total_records,
                merchant_id
            )

            skipped_records += 1
            duplicate_merchant_ids += 1
            continue

        # Track duplicate account numbers.
        if account_number in seen_account_numbers:

            logger.warning(
                "DUPLICATE DETECTION | Skipping record=%d | duplicate account_number",
                total_records
            )

            skipped_records += 1
            duplicate_account_numbers += 1
            continue

        # Transform email and identify duplicates.
        email, email_domain, duplicate_email = transform_email(
            email,
            seen_emails
        )

        merchant_dict["email"] = email
        merchant_dict["email_domain"] = email_domain
        merchant_dict["duplicate_email"] = duplicate_email

        if duplicate_email == "Duplicate":

            duplicate_emails += 1

            logger.warning(
                "DUPLICATE DETECTION | Retaining record=%d | duplicate email=%s",
                total_records,
                email
            )

        # Derive merchant segment.
        merchant_dict["segment"] = transform_segment(category)

        # Derive merchant location.
        merchant_dict["location"] = transform_location(
            city,
            state
        )

        # Derive active status.
        merchant_dict["is_active"] = transform_is_active(
            merchant_status
        )

        # Derive merchant tenure.
        (
            merchant_tenure_days,
            tenure_category
        ) = transform_merchant_tenure(created_at)

        merchant_dict["merchant_tenure_days"] = (
            merchant_tenure_days
        )

        merchant_dict["tenure_category"] = tenure_category

        # Build output using the established column order.
        ordered_merchant = {
            column: merchant_dict.get(column)
            for column in MERCHANT_COLUMN_ORDER
        }

        # Validate essential output fields only.
        required_output_fields = [
            "merchant_id",
            "account_number"
        ]

        invalid_output = any(
            ordered_merchant.get(field) is None
            for field in required_output_fields
        )

        if invalid_output:

            logger.warning(
                "VALIDATION | Skipping record=%d | "
                "missing essential output field",
                total_records
            )

            skipped_records += 1
            continue

        # Track nullable field quality issues.
        for field in field_quality_issues:

            if ordered_merchant.get(field) is None:

                field_quality_issues[field] += 1

                logger.warning(
                    "DATA QUALITY | Record=%d | field=%s | "
                    "missing or invalid nullable value",
                    total_records,
                    field
                )

        # Register valid unique identifiers.
        seen_merchant_ids.add(merchant_id)
        seen_account_numbers.add(account_number)

        successful_records += 1
        transformed_merchants_list.append(ordered_merchant)

        logger.info(
            "SUCCESS | Merchant transformation completed | "
            "record=%d | merchant_id=%s",
            total_records,
            merchant_id
        )

    logger.info(
        "SUMMARY | Transformation completed | "
        "total=%d | successful=%d | skipped=%d | "
        "duplicate_merchant_ids=%d | duplicate_account_numbers=%d | "
        "duplicate_emails=%d | field_quality_issues=%s",
        total_records,
        successful_records,
        skipped_records,
        duplicate_merchant_ids,
        duplicate_account_numbers,
        duplicate_emails,
        field_quality_issues
    )

    return transformed_merchants_list