import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from extract_response_validator.response_validator import validate_extracts
from extract_response_validator.merchants_extractor import extract_merchants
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
    "email",
    "phone_number",
    "account_number",
    "merchant_status",
    "created_at",
]
merchants_nullable_fields = [
    "category",
    "city",
    "state",
]
def merchants_response_validator():
    return validate_extracts(domain='merchant',
                             extracts=extract_merchants(),
                             required_fields=merchants_required_fields,
                             non_nullable_fields=merchants_non_nullable_fields,
                             nullable_fields=merchants_nullable_fields)
