from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from core.database import get_db
from api.auth import get_current_user
from models.users import User, UserRole
from models.schedule import DayOfWeek, MentorSchedule
from schemas.schedule import DayOfWeekResponseSchema, MentorScheduleCreateSchema, MentorScheduleUpdateSchema, MentorScheduleResponseSchema

router = APIRouter(prefix="/schedule", tags=["schedule"])


def require_role(current_user: User, role: UserRole):
    if current_user.role != role and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="You do not have permission")


@router.get("/days/", response_model=list[DayOfWeekResponseSchema])
def get_days(db: Session = Depends(get_db)):
    return db.query(DayOfWeek).order_by(DayOfWeek.id).all()


@router.get("/{mentor_id}", response_model=list[MentorScheduleResponseSchema])
def get_mentor_schedule(mentor_id: int, db: Session = Depends(get_db)):
    mentor = db.query(User).filter(User.id == mentor_id, User.role == UserRole.MENTOR).first()

    if not mentor:
        raise HTTPException(404, "Mentor not found")

    return db.query(MentorSchedule).filter(MentorSchedule.mentor_id == mentor_id).order_by(MentorSchedule.day_of_week, MentorSchedule.start_time).all()


@router.post("/", response_model=MentorScheduleResponseSchema, status_code=status.HTTP_201_CREATED)
def create_schedule(data: MentorScheduleCreateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_role(current_user, UserRole.MENTOR)

    if data.end_time <= data.start_time:
        raise HTTPException(400, "End time must be after start time")

    day = db.query(DayOfWeek).filter(DayOfWeek.id == data.day_of_week).first()

    if not day:
        raise HTTPException(404, "Day of week not found")

    existing = db.query(MentorSchedule).filter(
        MentorSchedule.mentor_id == current_user.id,
        MentorSchedule.day_of_week == data.day_of_week,
        MentorSchedule.start_time < data.end_time,
        MentorSchedule.end_time > data.start_time
    ).first()

    if existing:
        raise HTTPException(409, "Schedule time overlaps another interval")

    schedule = MentorSchedule(
        mentor_id=current_user.id,
        day_of_week=data.day_of_week,
        start_time=data.start_time,
        end_time=data.end_time,
        is_available=data.is_available
    )

    db.add(schedule)
    db.commit()
    db.refresh(schedule)

    return schedule


@router.patch("/{schedule_id}", response_model=MentorScheduleResponseSchema)
def update_schedule(schedule_id: int, data: MentorScheduleUpdateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_role(current_user, UserRole.MENTOR)

    schedule = db.query(MentorSchedule).filter(MentorSchedule.id == schedule_id).first()

    if not schedule:
        raise HTTPException(404, "Schedule not found")

    if (current_user.role != UserRole.ADMIN and schedule.mentor_id != current_user.id):
        raise HTTPException(403, "You cannot edit this schedule")

    update_data = data.model_dump(exclude_unset=True)

    new_start = update_data.get("start_time", schedule.start_time)
    new_end = update_data.get("end_time", schedule.end_time)
    new_day = update_data.get("day_of_week", schedule.day_of_week)

    if new_end <= new_start:
        raise HTTPException(400, "End time must be after start time")

    if "day_of_week" in update_data:
        day = db.query(DayOfWeek).filter(DayOfWeek.id == new_day).first()

        if not day:
            raise HTTPException(404, "Day of week not found")

    conflict = db.query(MentorSchedule).filter(
        MentorSchedule.mentor_id == schedule.mentor_id,
        MentorSchedule.day_of_week == new_day,
        MentorSchedule.id != schedule.id,
        MentorSchedule.start_time < new_end,
        MentorSchedule.end_time > new_start
    ).first()

    if conflict:
        raise HTTPException(409, "Schedule time overlaps another interval")

    for field, value in update_data.items():
        setattr(schedule, field, value)

    db.commit()
    db.refresh(schedule)

    return schedule


@router.delete("/{schedule_id}")
def delete_schedule(schedule_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_role(current_user, UserRole.MENTOR)

    schedule = db.query(MentorSchedule).filter(MentorSchedule.id == schedule_id).first()

    if not schedule:
        raise HTTPException(404, "Schedule not found")

    if (current_user.role != UserRole.ADMIN and schedule.mentor_id != current_user.id):
        raise HTTPException(403, "You cannot delete this schedule")

    db.delete(schedule)
    db.commit()

    return {"detail": "Schedule deleted successfully"}
