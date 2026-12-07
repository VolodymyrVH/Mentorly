from datetime import time, datetime
from pydantic import BaseModel, Field, ConfigDict


class DayOfWeekResponseSchema(BaseModel):
    id: int
    day: str

    model_config = ConfigDict(from_attributes=True)


class MentorScheduleCreateSchema(BaseModel):
    day_of_week: int
    start_time: time
    end_time: time
    is_available: bool = True


class MentorScheduleUpdateSchema(BaseModel):
    day_of_week: int | None = None
    start_time: time | None = None
    end_time: time | None = None
    is_available: bool | None = None


class MentorScheduleResponseSchema(BaseModel):
    id: int
    mentor_id: int
    day_of_week: int
    start_time: time
    end_time: time
    is_available: bool

    model_config = ConfigDict(from_attributes=True)

