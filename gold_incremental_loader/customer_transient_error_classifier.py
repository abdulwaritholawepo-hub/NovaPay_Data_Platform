from sqlalchemy.exc import DBAPIError
import re

TRANSIENT_SQL_SERVER_ERROR_CODES = [1205, 1222]


def is_transient_sql_server_error(error):
    if not isinstance(error, DBAPIError):
        return False

    original_error = error.orig
    error_args = original_error.args
    if not error_args:
        return False

    error_message = str(original_error)
    error_code_pattern = r"\((\d+)\)"
    error_code_match = re.search(error_code_pattern, error_message)
    if error_code_match is None:
        return False
    error_code = int(error_code_match.group(1))

    if error_code in TRANSIENT_SQL_SERVER_ERROR_CODES:
        return True
    else:
        return False