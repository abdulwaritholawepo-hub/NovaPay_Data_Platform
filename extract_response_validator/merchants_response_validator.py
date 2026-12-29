import sys
import os

sys.path.append(
    os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
)
from extract_response_validator.merchants_extractor import extract_merchants
from extract_response_validator.response_validator import validate_extracts



merchants_required_fields = [
    "merchant_id",
    "merchant_name",
    "category",
    "email",
    "phone_number",
    "city",
    "state",
    "account_number",
    "merchant_status",
    "created_at",
]

merchants_non_nullable_fields = [
    "merchant_id",
    "merchant_name",
    "account_number",
    "merchant_status",
    "created_at",
]

merchants_nullable_fields = [
    "email",
    "phone_number",
    "category",
    "city",
    "state",
]


def merchants_response_validator(data=None):
    if data is None:
        return validate_extracts(
            domain="merchant",
            extracts=extract_merchants(),
            required_fields=merchants_required_fields,
            non_nullable_fields=merchants_non_nullable_fields,
            nullable_fields=merchants_nullable_fields,
        )
    else:
        return validate_extracts(
            domain="merchant",
            extracts=data,
            required_fields=merchants_required_fields,
            non_nullable_fields=merchants_non_nullable_fields,
            nullable_fields=merchants_nullable_fields,
        )
