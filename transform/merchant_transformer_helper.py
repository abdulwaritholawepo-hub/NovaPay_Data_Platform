
from datetime import datetime, date


MERCHANT_COLUMN_ORDER = [
    "merchant_id",
    "merchant_name",
    "category",
    "segment",
    "email",
    "email_domain",
    "duplicate_email",
    "phone_number",
    "city",
    "state",
    "location",
    "account_number",
    "merchant_status",
    "is_active",
    "created_at",
    "merchant_tenure_days",
    "tenure_category"
]


CATEGORY_SEGMENT = {
    "Supermarket": "Retail",
    "E-commerce": "Digital Commerce",
    "Telecom": "Telecommunications",
    "Transport": "Mobility"
}


CATEGORY_MAPPING = {
    "supermarket": "Supermarket",
    "ecommerce": "E-commerce",
    "e commerce": "E-commerce",
    "e-commerce": "E-commerce",
    "telecom": "Telecom",
    "transport": "Transport"
}


STATE_MAPPING = {
    "fct": "Federal Capital Territory"
}


CANONICAL_STATUSES = [
    "Active",
    "Inactive",
    "Suspended"
]


IS_ACTIVE_MAPPING = {
    "Active": True,
    "Inactive": False,
    "Suspended": False
}


INVALID_MERCHANT_ID = "Invalid merchant ID"
INVALID_ACCOUNT_NUMBER = "Invalid account number"


MISSING_VALUES = {
    "", "null", "None", "N/A", "NA", "-"
}


def cleaning_key_value(key, value):

    if value is None:
        return None

    if isinstance(value, str):

        value = " ".join(value.split())

        if value.lower() in {
            missing_value.lower()
            for missing_value in MISSING_VALUES
        }:
            return None

    if key == "merchant_id":

        if isinstance(value, bool):
            return INVALID_MERCHANT_ID

        if not isinstance(value, int):
            return INVALID_MERCHANT_ID

        if value <= 0:
            return INVALID_MERCHANT_ID

        return value

    if key == "merchant_name":

        if not isinstance(value, str):
            return None

        return value if value else None

    if key == "category":

        if not isinstance(value, str):
            return None

        return CATEGORY_MAPPING.get(value.lower())

    if key == "email":

        if not isinstance(value, str):
            return None

        value = value.lower()

        if value.count("@") != 1:
            return None

        user_name, domain = value.split("@")

        if not user_name or not domain:
            return None

        if "." not in domain:
            return None

        if domain.startswith(".") or domain.endswith("."):
            return None

        return value

    if key == "phone_number":

        if not isinstance(value, str):
            return None

        value = (
            value.replace(" ", "")
            .replace("-", "")
            .replace("(", "")
            .replace(")", "")
        )

        if value.startswith("0"):
            value = "+234" + value[1:]

        elif value.startswith("234"):
            value = "+" + value

        if (
            not value.startswith("+234")
            or not value[4:].startswith(
                ("70", "80", "90", "91", "71", "81")
            )
            or not value[1:].isdigit()
            or len(value) != 14
        ):
            return None

        return value

    if key == "city":

        if not isinstance(value, str):
            return None

        return value.title()

    if key == "state":

        if not isinstance(value, str):
            return None

        value = value.lower()
        value = STATE_MAPPING.get(value, value)

        return value.title()

    if key == "account_number":

        if not isinstance(value, str):
            return INVALID_ACCOUNT_NUMBER

        value = (
            value.replace(" ", "")
            .replace("-", "")
            .replace(".", "")
            .replace(",", "")
        )

        if not value.isdigit():
            return INVALID_ACCOUNT_NUMBER

        if len(value) != 10:
            return INVALID_ACCOUNT_NUMBER

        return value

    if key == "merchant_status":

        if not isinstance(value, str):
            return None

        value = value.capitalize()

        if value not in CANONICAL_STATUSES:
            return None

        return value

    if key == "created_at":

        if isinstance(value, datetime):
            return value

        if not isinstance(value, str):
            return None

        try:
            return datetime.strptime(
                value,
                "%Y-%m-%dT%H:%M:%S"
            )

        except ValueError:
            return None

    return value


def transform_email(email, seen_emails):

    if email is None or not email:
        return None, None, None

    domain = email.split("@")[1]

    if email not in seen_emails:
        seen_emails.add(email)
        duplicate_email = "Unique"

    else:
        duplicate_email = "Duplicate"

    return email, domain, duplicate_email


def transform_event_email(
    email,
    merchant_id,
    seen_email_owners
):
    """
    Transform email for incremental merchant events.

    Tracks email ownership by merchant ID so that repeated
    events belonging to the same merchant do not incorrectly
    classify that merchant's email as a duplicate.
    """

    if email is None or not email:
        return None, None, None

    domain = email.split("@")[1]

    if email not in seen_email_owners:

        seen_email_owners[email] = merchant_id
        duplicate_email = "Unique"

    elif seen_email_owners[email] == merchant_id:

        duplicate_email = "Unique"

    else:

        duplicate_email = "Duplicate"

    return email, domain, duplicate_email


def transform_segment(category):

    if category is None:
        return None

    return CATEGORY_SEGMENT.get(category)


def transform_location(city, state):

    if city is None or state is None:
        return None

    return f"{city}, {state}"


def transform_is_active(merchant_status):

    if merchant_status is None:
        return None

    return IS_ACTIVE_MAPPING.get(merchant_status)


def transform_merchant_tenure(
    created_at,
    reference_date=None
):
    """
    Calculate merchant tenure.

    Baseline processing:
        Uses today's date when reference_date is omitted.

    Incremental event processing:
        Uses the event's effective_at as reference_date,
        preserving historical tenure calculations.
    """

    if created_at is None or not isinstance(created_at, datetime):
        return None, None

    if reference_date is None:
        reference_date = date.today()

    elif isinstance(reference_date, datetime):
        reference_date = reference_date.date()

    elif not isinstance(reference_date, date):
        return None, None

    merchant_tenure_days = (
        reference_date - created_at.date()
    ).days

    # A future creation date produces unavailable tenure.
    if merchant_tenure_days < 0:
        return None, None

    if merchant_tenure_days < 365:
        tenure_category = "New"

    elif merchant_tenure_days <= 1094:
        tenure_category = "Established"

    elif merchant_tenure_days <= 1824:
        tenure_category = "Experienced"

    else:
        tenure_category = "Veteran"

    return merchant_tenure_days, tenure_category
