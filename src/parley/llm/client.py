import logging
from functools import lru_cache
from typing import Any, TypeVar, cast

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from tenacity import retry, stop_after_attempt, wait_exponential

from parley.config import settings
from parley.llm.google import google_kwargs
from parley.metrics import record_tokens

T = TypeVar("T")

logger = logging.getLogger(__name__)


retry_llm = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.5, max=8),
    reraise=True,
)


def provider_kwargs() -> dict[str, Any]:
    """Connection settings for the configured provider."""
    if settings.llm_provider == "google_genai":
        return google_kwargs()
    return {}


@lru_cache(maxsize=1)
def chat_model() -> BaseChatModel:
    """Return the main chat model."""
    kwargs = provider_kwargs()
    if settings.llm_provider == "google_genai":
        kwargs["thinking_budget"] = settings.llm_thinking_budget
    return init_chat_model(
        settings.llm_model, model_provider=settings.llm_provider, **kwargs
    )


@lru_cache(maxsize=1)
def router_chat_model() -> BaseChatModel:
    """Return the cheap model used for routing."""
    return init_chat_model(
        settings.router_model, model_provider=settings.llm_provider, **provider_kwargs()
    )


def text_of(message: BaseMessage) -> str:
    """Extract the text of a model message."""
    content = message.content
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict):
            parts.append(block.get("text", ""))
    return "".join(parts)


def record_usage(message: BaseMessage, model: str | None = None) -> None:
    """Record a message's token usage."""
    usage = getattr(message, "usage_metadata", None)
    if not usage:
        return
    record_tokens(
        model or settings.llm_model,
        usage.get("input_tokens", 0) or 0,
        usage.get("output_tokens", 0) or 0,
    )


@retry_llm
def classify(prompt: str) -> str:
    """Run a routing prompt on the router model."""
    message = router_chat_model().invoke(prompt)
    record_usage(message, settings.router_model)
    text = text_of(message).strip()
    logger.debug("classify model=%s -> %r", settings.router_model, text)
    return text


@retry_llm
def extract(prompt: str, schema: type[T]) -> T:
    """Return the model's structured output for a prompt."""
    model = chat_model().with_structured_output(schema, include_raw=True)
    result = cast(dict, model.invoke(prompt))
    record_usage(result["raw"])
    logger.debug("extract parsed=%s", result["parsed"])
    return result["parsed"]


@retry_llm
def answer(prompt: str) -> str:
    """Return the model's text answer to a prompt."""
    message = chat_model().invoke(prompt)
    record_usage(message)
    return text_of(message).strip()
