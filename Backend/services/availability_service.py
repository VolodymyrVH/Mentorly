from datetime import date, datetime, time, timedelta
from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from models.schedule import DayOfWeek, MentorSchedule
from models.sessions import Session as SessionModel, StatusSession


SLOT_MINUTES = 30

ACTIVE_STATUSES = [
    StatusSession.PENDING,
    StatusSession.CONFIRMED,
    StatusSession.STARTED,
]


def get_day_of_week(db: Session, requested_date: date) -> DayOfWeek:
    day_name = requested_date.strftime("%A")

    day = (db.query(DayOfWeek).filter(func.lower(DayOfWeek.day) == day_name.lower()).first())

    if not day:
        raise HTTPException(status_code=500, detail=f"Day of week '{day_name}' is missing in day_of_week table")

    return day


def build_availability(db: Session, mentor_id: int, student_id: int, requested_date: date, duration_minutes: int,):
    if duration_minutes <= 0 or duration_minutes % SLOT_MINUTES != 0:
        raise HTTPException(status_code=400, detail="Session duration must be a positive multiple of 30 minutes")

    day_start = datetime.combine(requested_date, time.min)
    day_end = day_start + timedelta(days=1)

    day = get_day_of_week(db, requested_date)

    schedules = (db.query(MentorSchedule).filter(MentorSchedule.mentor_id == mentor_id, MentorSchedule.day_of_week == day.id, MentorSchedule.is_available.is_(True),).all())

    busy_sessions = (db.query(SessionModel).filter(SessionModel.status.in_(ACTIVE_STATUSES),
                                                   or_(SessionModel.mentor_id == mentor_id, SessionModel.student_id == student_id,),
                                                   SessionModel.datetime_start < day_end, SessionModel.datetime_end > day_start,).all())

    mentor_mask = 0
    student_mask = 0

    slots_per_day = 24 * 60 // SLOT_MINUTES

    for slot_index in range(slots_per_day):
        slot_start = day_start + timedelta(minutes=slot_index * SLOT_MINUTES)
        slot_end = slot_start + timedelta(minutes=SLOT_MINUTES)

        slot_start_time = slot_start.time()
        slot_end_time = slot_end.time()

        mentor_works = any(
            schedule.start_time <= slot_start_time
            and schedule.end_time >= slot_end_time
            for schedule in schedules
        )

        mentor_busy = any(
            session.mentor_id == mentor_id
            and session.datetime_start < slot_end
            and session.datetime_end > slot_start
            for session in busy_sessions
        )

        student_busy = any(
            session.student_id == student_id
            and session.datetime_start < slot_end
            and session.datetime_end > slot_start
            for session in busy_sessions
        )

        if mentor_works and not mentor_busy:
            mentor_mask |= 1 << slot_index

        if not student_busy:
            student_mask |= 1 << slot_index

    match_mask = mentor_mask & student_mask

    slots_needed = duration_minutes // SLOT_MINUTES
    required_mask = (1 << slots_needed) - 1

    available_slots = []

    for slot_index in range(slots_per_day - slots_needed + 1):
        candidate_mask = required_mask << slot_index

        if (match_mask & candidate_mask) == candidate_mask:
            slot_start = day_start + timedelta(minutes=slot_index * SLOT_MINUTES)
            slot_end = slot_start + timedelta(minutes=duration_minutes)

            available_slots.append({
                "datetime_start": slot_start.isoformat(),
                "datetime_end": slot_end.isoformat(),
            })

    def mask_to_string(mask: int) -> str:
        return "".join("1" if mask & (1 << i) else "0" for i in range(slots_per_day))

    return {
        "mentor_id": mentor_id,
        "student_id": student_id,
        "date": requested_date.isoformat(),
        "slot_minutes": SLOT_MINUTES,
        "duration_in_minutes": duration_minutes,

        # Результати математичної моделі
        "mentor_mask": mask_to_string(mentor_mask),
        "student_mask": mask_to_string(student_mask),
        "match_mask": mask_to_string(match_mask),

        "available_slots": available_slots,
    }


def check_mentor_working_hours(db: Session, mentor_id: int, datetime_start: datetime, datetime_end: datetime,):
    if datetime_start.date() != datetime_end.date():
        raise HTTPException(status_code=400, detail="Session must start and end on the same day")

    if (datetime_start.minute not in (0, 30) or datetime_start.second != 0 or datetime_start.microsecond != 0):
        raise HTTPException(status_code=400, detail="Session must start at a 30-minute interval")

    day = get_day_of_week(db, datetime_start.date())

    schedules = (db.query(MentorSchedule).filter(MentorSchedule.mentor_id == mentor_id, MentorSchedule.day_of_week == day.id, MentorSchedule.is_available.is_(True),).all())

    start_time = datetime_start.time().replace(tzinfo=None)
    end_time = datetime_end.time().replace(tzinfo=None)

    is_inside_schedule = any(schedule.start_time <= start_time and schedule.end_time >= end_time for schedule in schedules)

    if not is_inside_schedule:
        raise HTTPException(status_code=400, detail="Session is outside mentor working hours")
