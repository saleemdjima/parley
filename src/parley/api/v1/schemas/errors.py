from enum import StrEnum

from parley.api.v1.schemas.common import ApiModel


class ErrorCode(StrEnum):
    """Stable error codes."""

    invalid_request = "invalid_request"
    unauthenticated = "unauthenticated"
    forbidden = "forbidden"
    not_found = "not_found"
    conflict = "conflict"
    conversation_read_only = "conversation_read_only"
    dataset_too_large = "dataset_too_large"
    unsupported_media_type = "unsupported_media_type"
    question_invalid = "question_invalid"
    dataset_url_invalid = "dataset_url_invalid"
    dataset_unreachable = "dataset_unreachable"
    dataset_not_parquet = "dataset_not_parquet"
    dataset_unsupported = "dataset_unsupported"
    dataset_limit_reached = "dataset_limit_reached"
    rate_limited = "rate_limited"
    quota_exceeded = "quota_exceeded"
    service_unavailable = "service_unavailable"
    query_too_expensive = "query_too_expensive"
    query_failed = "query_failed"
    llm_unavailable = "llm_unavailable"
    internal = "internal"
    not_implemented = "not_implemented"


class ErrorBody(ApiModel):
    """What went wrong, with the request ID to quote in a bug report."""

    code: ErrorCode
    message: str
    request_id: str


class ErrorResponse(ApiModel):
    """Body of every non-2xx response."""

    error: ErrorBody
