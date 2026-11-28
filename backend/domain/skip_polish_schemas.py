from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class TrialSkipPolish(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    piece: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    backlog: int


class ConfirmSkipPolish(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
