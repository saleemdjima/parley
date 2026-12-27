import logging

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from parley.api.v1.schemas.generated import ErrorBody, ErrorCode, ErrorResponse

logger = logging.getLogger(__name__)

V1_PREFIX = "/v1/"

STATUS_BY_CODE: dict[ErrorCode, int] = {
    ErrorCode.invalid_request: 400,
    ErrorCode.unauthenticated: 401,
    ErrorCode.forbidden: 403,
    ErrorCode.not_found: 404,
    ErrorCode.conflict: 409,
    ErrorCode.conversation_read_only: 409,
    ErrorCode.dataset_too_large: 413,
    ErrorCode.unsupported_media_type: 415,
    ErrorCode.question_invalid: 422,
    ErrorCode.dataset_url_invalid: 422,
    ErrorCode.dataset_unreachable: 422,
    ErrorCode.dataset_not_parquet: 422,
    ErrorCode.dataset_unsupported: 422,
    ErrorCode.query_too_expensive: 422,
    ErrorCode.dataset_limit_reached: 429,
    ErrorCode.rate_limited: 429,
    ErrorCode.quota_exceeded: 429,
    ErrorCode.internal: 500,
    ErrorCode.query_failed: 500,
    ErrorCode.not_implemented: 501,
    ErrorCode.service_unavailable: 503,
    ErrorCode.llm_unavailable: 503,
}


class ApiError(Exception):
    """An error returned to the client with a stable code."""

    def __init__(
        self, code: ErrorCode, message: str, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.headers = headers or {}


def is_v1(request: Request) -> bool:
    """Whether the request targets the v1 API."""
    return request.url.path.startswith(V1_PREFIX)


def error_response(
    request: Request,
    code: ErrorCode,
    message: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build the standard v1 error response."""
    request_id = getattr(request.state, "request_id", "unknown")
    error = ErrorBody(code=code, message=message, request_id=request_id)
    body = ErrorResponse(error=error)
    all_headers = {"X-Request-ID": request_id}
    if headers:
        all_headers.update(headers)
    return JSONResponse(
        status_code=STATUS_BY_CODE[code],
        content=body.model_dump(mode="json"),
        headers=all_headers,
    )


def describe_validation_error(exc: RequestValidationError) -> str:
    """Summarize validation errors without echoing the input values."""
    parts = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"])
        parts.append(f"{location}: {error['msg']}")
    return "; ".join(parts)


async def handle_api_error(request: Request, exc: Exception) -> Response:
    """Return an ApiError in the standard format."""
    if not isinstance(exc, ApiError):
        raise exc
    return error_response(request, exc.code, exc.message, exc.headers)


async def handle_validation_error(request: Request, exc: Exception) -> Response:
    """Turn invalid input into 400 invalid_request on v1."""
    if not isinstance(exc, RequestValidationError):
        raise exc
    if not is_v1(request):
        return await request_validation_exception_handler(request, exc)
    return error_response(
        request, ErrorCode.invalid_request, describe_validation_error(exc)
    )


async def handle_http_error(request: Request, exc: Exception) -> Response:
    """Turn framework HTTP errors (unknown route, wrong method) into v1 errors."""
    if not isinstance(exc, StarletteHTTPException):
        raise exc
    if not is_v1(request):
        return await http_exception_handler(request, exc)
    if exc.status_code == 404:
        return error_response(request, ErrorCode.not_found, "Not found.")
    return error_response(request, ErrorCode.invalid_request, str(exc.detail))


async def handle_unexpected_error(request: Request, exc: Exception) -> Response:
    """Log the crash and return 500 internal without leaking details."""
    request_id = getattr(request.state, "request_id", "unknown")
    logger.error("unhandled error id=%s", request_id, exc_info=exc)
    if not is_v1(request):
        return PlainTextResponse("Internal Server Error", status_code=500)
    return error_response(request, ErrorCode.internal, "Unexpected server error.")


def register_error_handlers(app: FastAPI) -> None:
    """Install the v1 error format on the app."""
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
