import logging

from langchain_core.embeddings import Embeddings

from parley.config import settings
from parley.llm.google import google_kwargs

logger = logging.getLogger(__name__)


def build_embeddings() -> Embeddings:
    """Return the configured embeddings model."""
    provider = settings.embeddings_provider.lower()
    logger.debug("build_embeddings provider=%s", provider)

    if provider == "google":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        return GoogleGenerativeAIEmbeddings(
            model=settings.embeddings_model_google, **google_kwargs()
        )

    if provider == "huggingface":
        from langchain_huggingface import HuggingFaceEmbeddings

        return HuggingFaceEmbeddings(model_name=settings.embeddings_model_hf)

    raise ValueError(f"Unknown embeddings provider: {provider}")
