
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

import logging

from datetime import datetime

from extract_response_validator.merchants_response_validator import (
    merchants_response_validator
)

from transform.merchant_transformer_helper import (
    MERCHANT_COLUMN_ORDER,
    INVALID_MERCHANT_ID,
    INVALID_MERCHANT_NAME,
    INVALID_ACCOUNT_NUMBER,
    INVALID_MERCHANT_STATUS,
    INVALID_CREATED_AT,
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

    # Track missing or invalid optional fields.
    field_quality_issues = {
        "category": 0,
        "email": 0,
        "phone_number": 0,
        "city": 0,
        "state": 0
    }

    logger.info("VALIDATION | Starting merchant response validation")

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

        # Validate merchant name.
        if (
            merchant_name is None
            or not merchant_name
            or merchant_name == INVALID_MERCHANT_NAME
        ):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing merchant_name",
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

        # Validate merchant status.
        if (
            merchant_status is None
            or merchant_status == INVALID_MERCHANT_STATUS
        ):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing merchant_status",
                total_records
            )
            skipped_records += 1
            continue

        # Validate created_at.
        if (
            created_at is None
            or created_at == INVALID_CREATED_AT
            or not isinstance(created_at, datetime)
        ):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid/missing created_at",
                total_records
            )
            skipped_records += 1
            continue

        # Track field-level quality issues.
        optional_fields = {
            "category": category,
            "email": email,
            "phone_number": phone_number,
            "city": city,
            "state": state
        }

        for field, value in optional_fields.items():

            if value is None:
                field_quality_issues[field] += 1

                logger.warning(
                    "DATA QUALITY | Record=%d | field=%s | "
                    "missing or invalid optional value",
                    total_records,
                    field
                )

        # Duplicate merchant ID detection.
        if merchant_id in seen_merchant_ids:

            logger.warning(
                "DUPLICATE DETECTION | Skipping record=%d | duplicate merchant_id=%s",
                total_records,
                merchant_id
            )

            skipped_records += 1
            duplicate_merchant_ids += 1
            continue

        # Duplicate account number detection.
        if account_number in seen_account_numbers:

            logger.warning(
                "DUPLICATE DETECTION | Skipping record=%d | duplicate account_number",
                total_records
            )

            skipped_records += 1
            duplicate_account_numbers += 1
            continue

        # Email duplication does not cause the record to be skipped.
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

        if (
            merchant_tenure_days is None
            or tenure_category is None
            or merchant_tenure_days < 0
        ):
            logger.warning(
                "VALIDATION | Skipping record=%d | invalid merchant tenure",
                total_records
            )
            skipped_records += 1
            continue

        merchant_dict["merchant_tenure_days"] = merchant_tenure_days
        merchant_dict["tenure_category"] = tenure_category

        # Build the output using the established column order.
        ordered_merchant = {
            column: merchant_dict.get(column)
            for column in MERCHANT_COLUMN_ORDER
        }

        # Validate essential output fields only.
        required_output_fields = [
            "merchant_id",
            "merchant_name",
            "account_number",
            "merchant_status",
            "created_at",
            "merchant_tenure_days",
            "tenure_category"
        ]

        invalid_output = any(
            ordered_merchant.get(field) is None
            for field in required_output_fields
        )

        if invalid_output:
            logger.warning(
                "VALIDATION | Skipping record=%d | missing required output field",
                total_records
            )
            skipped_records += 1
            continue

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
