from rest_framework.views import exception_handler


def wallet_exception_handler(exc, context):
    """Give framework errors (malformed JSON, wrong method) the same
    {"error": {"code", "message"}} shape as the rest of the API."""
    response = exception_handler(exc, context)
    if response is not None:
        code = getattr(exc, "default_code", "error")
        message = response.data.get("detail", str(exc)) if isinstance(response.data, dict) else str(exc)
        response.data = {"error": {"code": code, "message": str(message)}}
    return response
