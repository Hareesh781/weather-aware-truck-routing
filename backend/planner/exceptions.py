from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class UpstreamError(APIException):
    """A third-party routing, weather or geocoding service failed."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "upstream_unavailable"


class PlanningError(APIException):
    """The request is well formed but no plan can be made for it."""

    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "cannot_plan"


def _first_message(detail):
    if isinstance(detail, dict):
        return _first_message(next(iter(detail.values())))
    if isinstance(detail, list):
        return _first_message(detail[0])
    return str(detail)


def api_exception_handler(exc, context):
    """Give every error the same shape: {"error": "<sentence>", "fields": {...}}."""
    response = exception_handler(exc, context)
    if response is not None:
        data = response.data
        detail = data.get("detail", data) if isinstance(data, dict) else data
        fields = data if isinstance(data, dict) and "detail" not in data else {}
        response.data = {"error": _first_message(detail), "fields": fields}
    return response
