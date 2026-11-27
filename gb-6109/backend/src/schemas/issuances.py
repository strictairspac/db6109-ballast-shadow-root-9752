from pydantic import BaseModel, Field


class IssuanceInput(BaseModel):
    changes: list[dict] = Field(min_length=1, max_length=32)


class ReversalInput(BaseModel):
    reason: str = Field(min_length=3, max_length=320)


class IssuanceEntry(BaseModel):
    id: int
    seq: int
    changes: list[dict]
    actor: str
    created_at: int
    reversed: bool


class ReversalEntry(BaseModel):
    id: int
    target_id: int
    status: str
    earliest_id: int | None
    earliest: IssuanceEntry | None
    reason: str
    revision: int | None
    actor: str
    created_at: int


class RootSnapshot(BaseModel):
    revision: int
    updated_at: int
    recipes: list[dict]
    issuances: list[IssuanceEntry]
    reversals: list[ReversalEntry]
