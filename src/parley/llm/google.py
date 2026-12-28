from typing import Any

from parley.config import Settings, settings


def google_kwargs(config: Settings = settings) -> dict[str, Any]:
    """How Google chat and embedding models connect: Vertex AI or the Gemini API key."""
    if config.google_backend == "vertex":
        return {
            "vertexai": True,
            "project": config.gcp_project,
            "location": config.gcp_location,
        }
    if config.google_api_key:
        return {"google_api_key": config.google_api_key}
    return {}
