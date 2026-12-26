from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Base class of every contract model."""

    model_config = ConfigDict(extra="forbid", frozen=True)
