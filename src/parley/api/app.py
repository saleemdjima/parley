import asyncio
import logging
import time
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from parley.api.routes.chat import router as chat_router
from parley.api.routes.datasets import router as datasets_router
from parley.api.routes.docs import router as docs_router
from parley.api.routes.users import router as users_router
from parley.api.v1.contract import install_contract
from parley.api.v1.errors import register_error_handlers
from parley.config import settings, setup_logging
from parley.config.logging import request_id_var
from parley.graph import set_stateful_graph
from parley.memory import open_checkpointer, open_store
from parley.sql.catalog import get_catalog

logger = logging.getLogger(__name__)


async def warm_catalog() -> None:
    """Build the taxi catalog in the background at startup."""
    try:
        await asyncio.to_thread(get_catalog)
    except Exception:
        logger.exception("catalog warm-up failed")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Open the memory backends and warm the catalog for the app's lifetime."""
    task = asyncio.create_task(warm_catalog())
    app.state.store = None
    async with AsyncExitStack() as stack:
        try:
            checkpointer = await stack.enter_async_context(open_checkpointer())
            store = await stack.enter_async_context(open_store())
            set_stateful_graph(checkpointer, store)
            app.state.store = store
            logger.info("conversation memory enabled")
        except Exception:
            logger.exception("memory setup failed; serving stateless")
        yield
    task.cancel()


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    setup_logging()
    app = FastAPI(
        title="parley",
        version="0.1.0",
        lifespan=lifespan,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    register_error_handlers(app)

    origins = [o.strip() for o in settings.cors_allow_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Tag each request with an ID and log its duration."""
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        token = request_id_var.set(request_id)
        try:
            start = time.perf_counter()
            response = await call_next(request)
            elapsed_ms = (time.perf_counter() - start) * 1000
            response.headers["X-Request-ID"] = request_id
            logger.info(
                "request %s %s -> %s %.1fms",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
            )
            return response
        finally:
            request_id_var.reset(token)

    app.include_router(chat_router)
    app.include_router(datasets_router)
    app.include_router(docs_router)
    app.include_router(users_router)
    install_contract(app)
    return app


app = create_app()
