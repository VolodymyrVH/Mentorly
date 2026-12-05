from datetime import time, datetime
from pydantic import BaseModel, Field, ConfigDict


class ReviewCreateSchema(BaseModel):
    mentor_id: int
    rating: int = Field(ge=1, le=5)
    comment: str | None = None


class ReviewUpdateSchema(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = None


class ReviewResponseSchema(BaseModel):
    id: int
    student_id: int
    mentor_id: int
    rating: int
    comment: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)