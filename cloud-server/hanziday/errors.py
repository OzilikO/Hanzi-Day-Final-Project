"""Every error is answered as {"error": "<message>"}, as in the assignments."""

from rest_framework.views import exception_handler


def _first_message(data) -> str:
    """The first readable message of a REST framework error."""
    if isinstance(data, dict):
        field, value = next(iter(data.items()))
        message = _first_message(value)
        if field in ("detail", "non_field_errors"):
            return message
        return f"{field.replace('_', ' ').capitalize()}: {message}"
    if isinstance(data, list):
        return _first_message(data[0]) if data else "Invalid request."
    return str(data)


def json_error(exception, context):
    response = exception_handler(exception, context)
    if response is not None:
        response.data = {"error": _first_message(response.data)}
    return response
