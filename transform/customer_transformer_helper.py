
from datetime import datetime, date
import math


INVALID_AGE = "Invalid Age"
INVALID_CUSTOMER_ID = "Invalid customer ID"
INVALID_ACCOUNT_NUMBER = "Invalid account number"
INVALID_EMAIL_ADDRESS = "Invalid email address"
INVALID_PHONE_NUMBER = "Invalid number format"
INVALID_ACCOUNT_DATE = "Invalid Account Date"

gmail_separator = "@"

MISSING_VALUES = {
    "", "null", "NULL", "None", "none",
    "N/A", "n/a", "NA", "na", "-"
}

NORMALIZED_MISSING_VALUES = {
    value.lower() for value in MISSING_VALUES
}


COLUMN_ORDER = [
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
    "email",
    "email_domain",
    "duplicate_email",
    "account_status",
    "wallet_balance",
    "wallet_segment",
    "risk_level",
    "risk_flag",
    "created_at",
    "account_tenure_days",
    "customer_lifetime_stage",
]


# ---------------------------------------------------------
# FIELD CLEANING
# ---------------------------------------------------------

def clean_transform_value(key, val, missing_values=MISSING_VALUES):

    # Essential creation date must be validated before
    # generic missing-value handling.
    if key == "created_at":
        return clean_created_at_and_date_of_birth(
            val=val,
            key=key
        )

    # Missing account numbers are invalid because the field
    # is essential.
    if key == "account_number":
        if val is None:
            return INVALID_ACCOUNT_NUMBER

        if isinstance(val, str):
            val = val.strip()

            if val.lower() in {
                value.lower() for value in missing_values
            }:
                return INVALID_ACCOUNT_NUMBER

        return clean_account_number(val=val)

    # Normalize surrounding whitespace without changing
    # the original casing of general string values.
    if isinstance(val, str):
        val = val.strip()

        if val.lower() in NORMALIZED_MISSING_VALUES:
            return None

    # Customer ID retains its existing missing-value contract.
    if key == "customer_id":
        return clean_customer_id(val=val)

    if key == "wallet_balance":
        return clean_wallet_balance(val=val)

    # Optional fields always pass through their cleaners.
    if key == "email":
        return clean_email(val=val)

    if key == "gender":
        return clean_gender(val=val)

    if key == "phone_number":
        return clean_phone_number(val=val)

    if key == "date_of_birth":
        return clean_created_at_and_date_of_birth(
            val=val,
            key=key
        )

    if isinstance(val, str):

        if key in {"first_name", "last_name"}:
            return val.title()

        if key == "account_status":
            return clean_account_status(val=val)

    return val


# ---------------------------------------------------------
# CUSTOMER ID
# ---------------------------------------------------------

def clean_customer_id(val):

    if val is None:
        return None

    if isinstance(val, bool):
        return INVALID_CUSTOMER_ID

    if not isinstance(val, int):
        return INVALID_CUSTOMER_ID

    if val <= 0:
        return INVALID_CUSTOMER_ID

    return val


# ---------------------------------------------------------
# WALLET BALANCE
# ---------------------------------------------------------

def clean_wallet_balance(val):

    if val is None:
        return None

    if isinstance(val, bool):
        return None

    if isinstance(val, str):
        val = val.replace(",", "")

    try:
        val = float(val)
    except (ValueError, TypeError):
        return None

    if not math.isfinite(val):
        return None

    if val < 0:
        return None

    return round(val, 2)


# ---------------------------------------------------------
# ACCOUNT NUMBER
# ---------------------------------------------------------

def clean_account_number(val):

    if not isinstance(val, str):
        return INVALID_ACCOUNT_NUMBER

    val = (
        val.strip()
        .replace(" ", "")
        .replace("-", "")
        .replace(".", "")
        .replace(",", "")
    )

    if not val.isdigit():
        return INVALID_ACCOUNT_NUMBER

    if len(val) != 10:
        return INVALID_ACCOUNT_NUMBER

    return val


# ---------------------------------------------------------
# EMAIL
# ---------------------------------------------------------

def clean_email(val):

    if not isinstance(val, str):
        return None

    val = val.strip().lower()

    if not val or any(char.isspace() for char in val):
        return None

    if val.count("@") != 1:
        return None

    user_name, domain = val.split("@")

    if not user_name or not domain or "." not in domain:
        return None

    first_text, separator, second_text = domain.partition(".")

    if not first_text or not second_text:
        return None

    return val


# ---------------------------------------------------------
# ACCOUNT STATUS
# ---------------------------------------------------------

def clean_account_status(val):

    if not isinstance(val, str):
        return "Unknown"

    val = val.strip().lower()

    if val in {"active", "enabled"}:
        return "Active"

    elif val in {"inactive", "disabled"}:
        return "Inactive"

    elif val == "closed":
        return "Closed"

    return "Unknown"


# ---------------------------------------------------------
# GENDER
# ---------------------------------------------------------

def clean_gender(val):

    if not isinstance(val, str):
        return None

    val = val.strip().lower()

    if val in {"male", "m"}:
        return "Male"

    if val in {"female", "f"}:
        return "Female"

    return None


# ---------------------------------------------------------
# PHONE NUMBER
# ---------------------------------------------------------

def clean_phone_number(val):

    if not isinstance(val, str):
        return None

    val = (
        val.strip()
        .replace("-", "")
        .replace("(", "")
        .replace(")", "")
        .replace(" ", "")
    )

    if not val:
        return None

    if val.startswith("0"):
        val = "+234" + val[1:]

    elif val.startswith("234"):
        val = "+" + val

    if (
        not val.startswith("+234")
        or not val[1:].isdigit()
        or len(val) != 14
    ):
        return None

    return val


# ---------------------------------------------------------
# CREATION DATE AND DATE OF BIRTH
# ---------------------------------------------------------

def clean_created_at_and_date_of_birth(val, key):

    if key == "created_at":

        if isinstance(val, datetime):
            return val

        if not isinstance(val, str):
            raise ValueError(
                "Invalid customer account creation date."
            )

        try:
            return datetime.strptime(
                val,
                "%Y-%m-%dT%H:%M:%S"
            )
        except ValueError as exc:
            raise ValueError(
                "Invalid customer account creation date."
            ) from exc

    if key == "date_of_birth":

        if isinstance(val, datetime):
            return val.date()

        if isinstance(val, date):
            return val

        if not isinstance(val, str):
            return None

        try:
            return datetime.strptime(
                val,
                "%Y-%m-%d"
            ).date()

        except ValueError:
            return None

    return val


# ---------------------------------------------------------
# AGE
# ---------------------------------------------------------

def calculate_age(date_of_birth, reference_date=None):

    if date_of_birth is None:
        return INVALID_AGE

    elif isinstance(date_of_birth, datetime):
        date_of_birth = date_of_birth.date()

    elif isinstance(date_of_birth, date):
        pass

    else:
        return INVALID_AGE

    if reference_date is None:

        today = date.today()

        age = today.year - date_of_birth.year

        if (
            date_of_birth.month,
            date_of_birth.day
        ) > (
            today.month,
            today.day
        ):
            age -= 1

    elif isinstance(reference_date, datetime):

        reference_date = reference_date.date()

        age = reference_date.year - date_of_birth.year

        if (
            date_of_birth.month,
            date_of_birth.day
        ) > (
            reference_date.month,
            reference_date.day
        ):
            age -= 1

    elif isinstance(reference_date, date):

        age = reference_date.year - date_of_birth.year

        if (
            date_of_birth.month,
            date_of_birth.day
        ) > (
            reference_date.month,
            reference_date.day
        ):
            age -= 1

    else:
        raise TypeError("wrong datatype")

    if age < 0 or age > 120:
        return INVALID_AGE

    return age


# ---------------------------------------------------------
# CUSTOMER SEGMENT
# ---------------------------------------------------------

def get_customer_segment(age):

    if age is None:
        return "Unknown"

    elif age < 0:
        return "Unknown"

    elif 0 <= age <= 17:
        return "Minor"

    elif 18 <= age <= 25:
        return "Young Adult"

    elif 26 <= age <= 40:
        return "Adult"

    elif 41 <= age <= 60:
        return "Middle Aged"

    elif 61 <= age <= 120:
        return "Senior"

    elif age > 120:
        return "Unknown"

    return "Unknown"


# ---------------------------------------------------------
# ACCOUNT TENURE
# ---------------------------------------------------------

def calculate_account_tenure(
    created_at,
    date_of_birth,
    reference_date=None
):

    if not created_at:
        return None, "Unknown"

    if not isinstance(created_at, datetime):
        return INVALID_ACCOUNT_DATE, "Unknown"

    if date_of_birth is not None and (
        not isinstance(date_of_birth, date)
        or isinstance(date_of_birth, datetime)
    ):
        return INVALID_ACCOUNT_DATE, "Unknown"

    if reference_date is None:
        reference_date = date.today()

    elif isinstance(reference_date, datetime):
        reference_date = reference_date.date()

    elif isinstance(reference_date, date):
        pass

    else:
        raise TypeError("wrong data type")

    if (
        date_of_birth is not None
        and created_at.date() < date_of_birth
    ):
        return INVALID_ACCOUNT_DATE, "Unknown"

    if created_at.date() > reference_date:
        return INVALID_ACCOUNT_DATE, "Unknown"

    account_tenure_days = (
        reference_date - created_at.date()
    ).days

    if 0 <= account_tenure_days <= 30:
        customer_lifetime_stage = "New Customer"

    elif 31 <= account_tenure_days <= 180:
        customer_lifetime_stage = "Growing Customer"

    elif 181 <= account_tenure_days <= 365:
        customer_lifetime_stage = "Established Customer"

    elif 366 <= account_tenure_days <= 1095:
        customer_lifetime_stage = "Loyal Customer"

    elif account_tenure_days >= 1096:
        customer_lifetime_stage = "Veteran Customer"

    else:
        customer_lifetime_stage = INVALID_ACCOUNT_DATE

    return account_tenure_days, customer_lifetime_stage


# ---------------------------------------------------------
# WALLET SEGMENT
# ---------------------------------------------------------

def get_wallet_segment(wallet_balance):

    if wallet_balance is None:
        return "Unknown"

    elif wallet_balance <= 10000:
        return "Low Value"

    elif wallet_balance <= 100000:
        return "Medium Value"

    elif wallet_balance <= 500000:
        return "High Value"

    return "Premium"


# ---------------------------------------------------------
# RISK DETAILS
# ---------------------------------------------------------

def get_risk_details(account_status, wallet_balance):

    if wallet_balance is None:

        risk_level, risk_flag = "Unknown", "Unknown"

    else:

        if (
            account_status == "Inactive"
            and wallet_balance >= 8_000_000
        ):
            risk_level = "Very High"

        elif (
            account_status == "Inactive"
            and wallet_balance > 500_000
        ):
            risk_level = "High"

        elif account_status == "Inactive":
            risk_level = "Medium"

        elif (
            account_status == "Active"
            and wallet_balance <= 100_000
        ):
            risk_level = "Low"

        elif (
            account_status == "Active"
            and wallet_balance <= 500_000
        ):
            risk_level = "Medium"

        elif (
            account_status == "Active"
            and wallet_balance > 500_000
        ):
            risk_level = "Low"

        else:
            risk_level = "Unknown"

        if risk_level in ("Very High", "High"):
            risk_flag = "Review Required"

        elif risk_level in ("Medium", "Low"):
            risk_flag = "Normal"

        else:
            risk_flag = "Unknown"

    return risk_level, risk_flag


# ---------------------------------------------------------
# CUSTOMER NAME
# ---------------------------------------------------------

def get_full_name(first_name, last_name):

    if not first_name or not last_name:
        return "Unknown"

    return first_name + " " + last_name


def get_customer_initials(first_name, last_name):

    if not first_name or not last_name:
        return "Unknown"

    return (
        first_name[0] + last_name[0]
    ).upper()


# ---------------------------------------------------------
# CUSTOMER AGE DETAILS
# ---------------------------------------------------------

def get_customer_age_details(
    date_of_birth,
    reference_date=None
):

    if date_of_birth is None:
        return "Unknown", None, "Not Eligible", "Unknown"

    age = calculate_age(
        date_of_birth,
        reference_date
    )

    if age == INVALID_AGE:
        return age, None, "Not Eligible", "Unknown"

    is_adult = age >= 18

    eligibility = (
        "Eligible"
        if is_adult
        else "Not Eligible"
    )

    customer_segment = get_customer_segment(age)

    return (
        age,
        is_adult,
        eligibility,
        customer_segment
    )


# ---------------------------------------------------------
# EMAIL DOMAIN
# ---------------------------------------------------------

def get_email_domain(email):

    if not email or email == INVALID_EMAIL_ADDRESS:
        return None

    if not isinstance(email, str):
        return None

    if email.count(gmail_separator) != 1:
        return None

    _, domain = email.split(gmail_separator)

    return domain
