import uuid
from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient

from parley.api.app import app as parley_app
from parley.api.v1.errors import STATUS_BY_CODE, ApiError, register_error_handlers
from parley.api.v1.schemas.generated import ErrorCode, MessageCreate


def build_app() -> FastAPI:
    """A small app with the v1 error handlers and a request ID."""
    app = FastAPI()
    register_error_handlers(app)

    @app.middleware("http")
    async def add_request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Give each request an ID, like the real app does."""
        request.state.request_id = uuid.uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.get("/v1/crash")
    async def crash() -> None:
        """Fail with an internal detail that must not leak."""
        raise RuntimeError("secret db password")

    @app.get("/v1/quota")
    async def quota() -> None:
        """Fail with a quota error that carries Retry-After."""
        raise ApiError(
            ErrorCode.quota_exceeded, "Daily limit reached.", {"Retry-After": "60"}
        )

    @app.post("/v1/messages")
    async def v1_messages(body: MessageCreate) -> dict[str, str]:
        """Accept a v1 message."""
        return {"ok": "yes"}

    @app.post("/legacy/messages")
    async def legacy_messages(body: MessageCreate) -> dict[str, str]:
        """Accept a message on a pre-v1 route."""
        return {"ok": "yes"}

    return app


@pytest.fixture
def client() -> TestClient:
    """A client that turns server crashes into 500 responses."""
    return TestClient(build_app(), raise_server_exceptions=False)


def test_every_error_code_has_a_status() -> None:
    """A code added to the spec without a status fails here, not in production."""
    assert set(STATUS_BY_CODE) == set(ErrorCode)


def test_crash_returns_internal_without_details(client: TestClient) -> None:
    """A 500 never reveals the exception message."""
    response = client.get("/v1/crash")

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal"
    assert "secret" not in response.text
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_api_error_keeps_its_status_and_headers(client: TestClient) -> None:
    """An ApiError maps to its status and keeps extra headers."""
    response = client.get("/v1/quota")

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert response.json()["error"]["code"] == "quota_exceeded"


def test_invalid_body_is_400_without_echoing_input(client: TestClient) -> None:
    """Validation errors become 400 invalid_request and do not repeat the input."""
    response = client.post("/v1/messages", json={"message": "", "password": "hunter2"})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert "body.message" in error["message"]
    assert "hunter2" not in response.text


def test_unknown_v1_route_is_not_found(client: TestClient) -> None:
    """Framework 404s use the v1 format."""
    response = client.get("/v1/nothing-here")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_legacy_routes_keep_the_fastapi_format(client: TestClient) -> None:
    """Routes outside /v1 keep {"detail": ...} so the deployed frontend still works."""
    response = client.post("/legacy/messages", json={})

    assert response.status_code == 422
    assert "detail" in response.json()


def test_real_app_uses_the_same_id_in_header_and_body() -> None:
    """The real app's middleware and handlers share one request ID."""
    client = TestClient(parley_app)
    response = client.get("/v1/nothing-here")

    request_id = response.headers["X-Request-ID"]
    assert len(request_id) == 32
    assert response.json()["error"]["request_id"] == request_id


def test_log_lines_carry_the_request_id(caplog: pytest.LogCaptureFixture) -> None:
    """The logging filter stamps each line with the current request's ID."""
    response = TestClient(parley_app).get("/v1/nothing-here")

    request_id = response.headers["X-Request-ID"]
    request_lines = [r for r in caplog.records if r.getMessage().startswith("request ")]
    assert request_lines
    assert request_lines[-1].request_id == request_id
