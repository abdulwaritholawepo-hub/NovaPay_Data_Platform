
from sqlalchemy import text


def create_merchant(conn, merchant_data):
    """
    Create a merchant and capture its initial snapshot in
    MerchantChangeEvents within the caller-managed transaction.

    The caller is responsible for committing or rolling back
    the transaction.

    Args:
        conn: Active SQLAlchemy database connection.
        merchant_data: Dictionary containing the merchant fields.

    Returns:
        int: Newly created merchant_id.
        None: Merchant account number already exists.
    """

    existing_merchant = conn.execute(
        text("""
            SELECT merchant_id
            FROM dbo.Merchants WITH (UPDLOCK, HOLDLOCK)
            WHERE account_number = :account_number
        """),
        {
            "account_number": merchant_data["account_number"]
        }
    ).scalar_one_or_none()

    if existing_merchant is not None:
        return None

    merchant_id = conn.execute(
        text("""
            INSERT INTO dbo.Merchants (
                merchant_name,
                category,
                email,
                phone_number,
                city,
                state,
                account_number,
                merchant_status,
                created_at
            )
            OUTPUT INSERTED.merchant_id
            VALUES (
                :merchant_name,
                :category,
                :email,
                :phone_number,
                :city,
                :state,
                :account_number,
                :merchant_status,
                :created_at
            )
        """),
        merchant_data
    ).scalar_one()

    merchant_snapshot = conn.execute(
        text("""
            SELECT
                merchant_id,
                merchant_name,
                category,
                email,
                phone_number,
                city,
                state,
                account_number,
                merchant_status,
                created_at
            FROM dbo.Merchants
            WHERE merchant_id = :merchant_id
        """),
        {"merchant_id": merchant_id}
    ).mappings().one()

    event_timestamp = conn.execute(
        text("SELECT SYSUTCDATETIME()")
    ).scalar_one()

    event_data = {
        **merchant_snapshot,
        "event_type": "merchant_insert",
        "event_sequence": 1,
        "effective_at": merchant_snapshot["created_at"],
        "recorded_at": event_timestamp
    }

    conn.execute(
        text("""
            INSERT INTO dbo.MerchantChangeEvents (
                merchant_id,
                event_type,
                effective_at,
                event_sequence,
                merchant_name,
                category,
                email,
                phone_number,
                city,
                state,
                account_number,
                merchant_status,
                created_at,
                recorded_at
            )
            VALUES (
                :merchant_id,
                :event_type,
                :effective_at,
                :event_sequence,
                :merchant_name,
                :category,
                :email,
                :phone_number,
                :city,
                :state,
                :account_number,
                :merchant_status,
                :created_at,
                :recorded_at
            )
        """),
        event_data
    )

    return merchant_id
