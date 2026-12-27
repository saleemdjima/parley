from importlib.resources import files
from typing import Any

import yaml
from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute

from parley.api.v1.errors import ApiError
from parley.api.v1.schemas.generated import ErrorCode

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


def load_spec() -> dict[str, Any]:
    """Read the OpenAPI contract shipped inside the package."""
    text = files("parley.api.v1").joinpath("openapi.yaml").read_text(encoding="utf-8")
    spec: dict[str, Any] = yaml.safe_load(text)
    return spec


async def not_implemented() -> None:
    """Placeholder for a contract route that is not built yet."""
    raise ApiError(ErrorCode.not_implemented, "This endpoint is not implemented yet.")


def served_operations(app: FastAPI) -> set[tuple[str, str]]:
    """The (METHOD, path) pairs the app already handles."""
    operations: set[tuple[str, str]] = set()
    for route in app.routes:
        if isinstance(route, APIRoute) and route.methods:
            for method in route.methods:
                operations.add((method, route.path))
    return operations


def add_stub_routes(app: FastAPI, spec: dict[str, Any]) -> None:
    """Register a 501 route for every v1 operation the app does not serve yet."""
    served = served_operations(app)
    for path, path_item in spec["paths"].items():
        if not path.startswith("/v1/"):
            continue
        for method, operation in path_item.items():
            if method not in HTTP_METHODS:
                continue
            if (method.upper(), path) in served:
                continue
            app.add_api_route(
                path,
                not_implemented,
                methods=[method.upper()],
                operation_id=operation["operationId"],
                include_in_schema=False,
            )


def install_contract(app: FastAPI) -> None:
    """Serve the hand-written spec and stub its unbuilt v1 routes."""
    spec = load_spec()
    add_stub_routes(app, spec)

    async def openapi_json() -> JSONResponse:
        """The v1 contract, exactly as written."""
        return JSONResponse(spec)

    async def swagger_ui() -> HTMLResponse:
        """Interactive documentation for the v1 contract."""
        return get_swagger_ui_html(openapi_url="/openapi.json", title="Parley API")

    app.add_api_route("/openapi.json", openapi_json, include_in_schema=False)
    app.add_api_route("/docs", swagger_ui, include_in_schema=False)
