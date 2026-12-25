from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# PostgreSQL text columns cannot store NUL characters: reject them with a 422.
NO_NUL = r"^[^\x00]*$"

Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=NO_NUL),
]
Description = Annotated[str, StringConstraints(max_length=5000, pattern=NO_NUL)]


class TaskCreate(BaseModel):
    title: Title
    description: Description | None = None
    done: bool = False


class TaskUpdate(BaseModel):
    """Every field is optional, but only `description` may be set to null."""

    title: Title = Field(default=None)
    description: Description | None = None
    done: bool = Field(default=None)


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    done: bool
    created_at: datetime
    updated_at: datetime
