import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from sqlalchemy.exc import DBAPIError

from gold_incremental_loader.customer_transient_error_classifier import (
    is_transient_sql_server_error
)


class FakeDatabaseError(Exception):
    pass


def create_dbapi_error(original_error):
    return DBAPIError.instance(
        statement="SELECT 1",
        params=None,
        orig=original_error,
        dbapi_base_err=Exception
    )


# Test 1: Non-DBAPIError exception returns False
def test_non_dbapi_error_returns_false():
    error = Exception("SQL Server error (1205)")

    result = is_transient_sql_server_error(error)

    assert result is False


# Test 2: DBAPIError with empty original error arguments returns False
def test_empty_original_error_args_returns_false():
    original_error = FakeDatabaseError()
    error = create_dbapi_error(original_error)

    result = is_transient_sql_server_error(error)

    assert result is False


# Test 3: DBAPIError without a recognisable error code returns False
def test_missing_error_code_returns_false():
    original_error = FakeDatabaseError("Lock request failed")
    error = create_dbapi_error(original_error)

    result = is_transient_sql_server_error(error)

    assert result is False


# Test 4: SQL Server deadlock error 1205 returns True
def test_deadlock_error_1205_returns_true():
    original_error = FakeDatabaseError(
        "Transaction was deadlocked (1205)"
    )
    error = create_dbapi_error(original_error)

    result = is_transient_sql_server_error(error)

    assert result is True


# Test 5: SQL Server lock timeout error 1222 returns True
def test_lock_timeout_error_1222_returns_true():
    original_error = FakeDatabaseError(
        "Lock request time out period exceeded (1222)"
    )
    error = create_dbapi_error(original_error)

    result = is_transient_sql_server_error(error)

    assert result is True


# Test 6: Unrecognised SQL Server error code returns False
def test_unrecognised_sql_server_error_returns_false():
    original_error = FakeDatabaseError(
        "SQL Server error (2627)"
    )
    error = create_dbapi_error(original_error)

    result = is_transient_sql_server_error(error)

    assert result is False
