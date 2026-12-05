from sqlalchemy import Column, Integer, String, Time, Boolean, ForeignKey, UniqueConstraint, CheckConstraint

from core.database import Base


class DayOfWeek(Base):
    __tablename__ = "day_of_week"

    id = Column(Integer, primary_key=True, index=True)
    day = Column(String(20), unique=True, nullable=False)


class MentorSchedule(Base):
    __tablename__ = "mentor_schedule"

    id = Column(Integer, primary_key=True, index=True)
    mentor_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    day_of_week = Column(Integer, ForeignKey("day_of_week.id"), nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    is_available = Column(Boolean, nullable=False, default=True)

    __table_args__ = (CheckConstraint("end_time > start_time", name="check_schedule_time"),)