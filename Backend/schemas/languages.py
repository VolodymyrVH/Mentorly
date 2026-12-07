from datetime import time, datetime
from pydantic import BaseModel, Field, ConfigDict


class LanguageCreateSchema(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class LanguageResponseSchema(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class MentorLanguageCreateSchema(BaseModel):
    language_id: int


class MentorLanguageResponseSchema(BaseModel):
    id: int
    mentor_id: int
    language_id: int

    model_config = ConfigDict(from_attributes=True)
