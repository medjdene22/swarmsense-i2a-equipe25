"""Request bodies of the Cloud write endpoints (pydantic)."""
from pydantic import BaseModel, Field


class MeasurementIn(BaseModel):
    hive_key: str = Field(min_length=1)
    observed_at_ms: int
    topic: str | None = None
    fields: dict = Field(default_factory=dict)
    fog_verdict: dict | None = None


class ApiaryIn(BaseModel):
    name: str = Field(min_length=1)


class HiveAssignIn(BaseModel):
    hive_key: str = Field(min_length=1)
    label: str | None = None


class UnlinkIn(BaseModel):
    chat_id: int


class LoginIn(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)
