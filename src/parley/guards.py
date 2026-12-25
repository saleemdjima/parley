import ipaddress
import logging
import socket
from urllib.parse import urlparse

from parley.config import settings
from parley.errors import InvalidDataset, InvalidQuestion

logger = logging.getLogger(__name__)

# Would break out of the read_parquet('...') string literal.
BLOCKED_URL_CHARS = frozenset("'\"\\ \t\r\n")
MAX_URL_LENGTH = 2048


def validate_question(question: str) -> str:
    """Strip a question and enforce it is non-empty and not too long."""
    cleaned = question.strip()
    if not cleaned:
        raise InvalidQuestion("Question must not be empty.")
    if len(cleaned) > settings.max_question_length:
        raise InvalidQuestion(
            f"Question too long (max {settings.max_question_length} characters)."
        )
    logger.debug("validate_question ok length=%d", len(cleaned))
    return cleaned


def _reject_internal_host(host: str) -> None:
    """Refuse hosts that resolve to private or reserved addresses."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise InvalidDataset("Dataset URL host could not be resolved.") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise InvalidDataset("Dataset URL resolves to a disallowed address.")


def validate_parquet_url(url: str) -> str:
    """Validate a user-supplied parquet URL and return it cleaned."""
    # Best effort: DuckDB re-resolves DNS when it fetches (rebinding).
    if not settings.allow_custom_datasets:
        raise InvalidDataset("Custom datasets are disabled on this server.")
    cleaned = (url or "").strip()
    if not cleaned:
        raise InvalidDataset("Dataset URL must not be empty.")
    if len(cleaned) > MAX_URL_LENGTH:
        raise InvalidDataset("Dataset URL is too long.")
    if BLOCKED_URL_CHARS & set(cleaned):
        raise InvalidDataset("Dataset URL contains invalid characters.")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise InvalidDataset("Dataset URL must use https.")
    if not parsed.hostname:
        raise InvalidDataset("Dataset URL has no host.")
    if not parsed.path.lower().endswith(".parquet"):
        raise InvalidDataset("Dataset URL must point to a .parquet file.")
    _reject_internal_host(parsed.hostname)
    logger.debug("validate_parquet_url ok host=%s", parsed.hostname)
    return cleaned
