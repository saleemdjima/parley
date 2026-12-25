from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Body of POST /chat."""

    message: str = Field(
        ..., description="Natural-language question about NYC taxi data."
    )
    thread_id: str | None = Field(
        None, description="Conversation id; omit to start a new one."
    )
    user_id: str | None = Field(None, description="Scopes long-term memory to a user.")
    language: str | None = Field(
        None,
        description="UI-selected reply language ('fr' or 'en'); the default when "
        "the question's language can't be told.",
    )
    dataset_url: str | None = Field(
        None,
        description="HTTPS URL of a public parquet file to query instead of the "
        "built-in taxi sample.",
    )


class UserCreate(BaseModel):
    """Body of POST /users."""

    pseudo: str = Field(..., description="Chosen display name; also the login handle.")


class UserProfile(BaseModel):
    """A user's public profile."""

    user_id: str = Field(
        ..., description="Normalized handle; scopes memory and conversations."
    )
    pseudo: str = Field(..., description="Display name as entered.")
    created_at: str = Field(..., description="ISO timestamp of account creation.")


class ChatResponse(BaseModel):
    """Answer returned by POST /chat."""

    route: str = Field(..., description="Which path answered: sql, rag, hybrid, error.")
    thread_id: str | None = Field(None, description="Conversation id to continue.")
    reasoning: str | None = Field(None, description="Why the router chose this path.")
    answer: str | None = Field(None, description="Natural-language answer.")
    sql: str | None = Field(None, description="The generated SQL, when the SQL path ran.")
    params: list | None = Field(None, description="Bound SQL parameters.")
    rows: list[dict] | None = Field(None, description="Result rows, when applicable.")
    context: str | None = Field(None, description="Retrieved doc context, for RAG.")
    metrics: dict | None = Field(None, description="Per-query token/cost/latency.")
