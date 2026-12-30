"""One place for outbound HTTP: timeouts, a generic client name and error mapping."""
import requests

from .exceptions import UpstreamError

# Kept open between calls: a new secure connection costs more than most replies.
_session = requests.Session()
_session.headers["User-Agent"] = "weather-truck-routing/1.0"
_session.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=16, max_retries=1))


class UpstreamRejected(UpstreamError):
    """The service answered but refused this request (HTTP 4xx)."""


def request_json(method, url, *, service, timeout=25, attempts=1, **kwargs):
    for attempt in range(1, attempts + 1):
        try:
            response = _session.request(method, url, timeout=timeout, **kwargs)
            break
        except requests.RequestException as exc:
            if attempt == attempts:
                raise UpstreamError(
                    f"The {service} service did not respond. Please try again."
                ) from exc
    if response.status_code == 429:
        raise UpstreamError(f"The {service} service is busy. Wait a minute and try again.")
    if 400 <= response.status_code < 500:
        raise UpstreamRejected(f"The {service} service could not handle this request.")
    if not response.ok:
        raise UpstreamError(f"The {service} service is unavailable. Please try again.")
    try:
        return response.json()
    except ValueError as exc:
        raise UpstreamError(f"The {service} service sent an unreadable reply.") from exc
