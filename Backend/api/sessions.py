from datetime import datetime, date, time, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import or_
from core.database import get_db
from models.users import User, UserRole
from models.sessions import Session as SessionModel, StatusSession
from models.disciplines import Discipline
from models.mentors import MentorDiscipline, MentorProfiles
from schemas.sessions import SessionCreateSchema, SessionResponseSchema, SessionUpdateSchema, SessionStatusUpdateSchema, SessionRescheduleSchema
from api.auth import get_current_user
from services.availability_service import build_availability, check_mentor_working_hours

router = APIRouter(prefix="/sessions", tags=["Sessions"])


ACTIVE_STATUSES = [
    StatusSession.PENDING,
    StatusSession.CONFIRMED,
    StatusSession.STARTED,
]


def get_session_or_404(session_id: int, db: Session):
    session = db.query(SessionModel).filter(SessionModel.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return session


def check_session_access(session: SessionModel, current_user: User):
    if (session.student_id != current_user.id and session.mentor_id != current_user.id and current_user.role != UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="You do not have access to this session")


def check_session_conflict(db: Session, mentor_id: int, student_id: int, datetime_start: datetime, datetime_end: datetime, exclude_session_id: int | None = None,):
    query = db.query(SessionModel).filter(SessionModel.status.in_(ACTIVE_STATUSES), SessionModel.datetime_start < datetime_end, SessionModel.datetime_end > datetime_start,
                                          or_(SessionModel.mentor_id == mentor_id, SessionModel.student_id == student_id))

    if exclude_session_id is not None:
        query = query.filter(SessionModel.id != exclude_session_id)

    if query.first():
        raise HTTPException(status_code=409,detail="The selected time overlaps another session")


def check_mentor_approved(mentor_id: int, db: Session):
    profile = db.query(MentorProfiles).filter(MentorProfiles.mentor_id == mentor_id).first()
    if not profile or not profile.approval_status:
        raise HTTPException(status_code=403, detail="Mentor is not approved")

    return profile


def check_mentor_discipline(mentor_id: int, discipline_id: int, db: Session):
    mentor_discipline = db.query(MentorDiscipline).filter(MentorDiscipline.mentor_id == mentor_id, MentorDiscipline.discipline_id == discipline_id).first()
    if not mentor_discipline:
        raise HTTPException(status_code=400, detail="Mentor does not teach this discipline")

    return mentor_discipline


def check_duration(datetime_start: datetime, datetime_end: datetime, required_minutes: int):
    actual_minutes = (datetime_end - datetime_start).total_seconds() / 60
    if actual_minutes != required_minutes:
        raise HTTPException(status_code=400, detail=f"Session duration must be {required_minutes} minutes")


@router.post("/", response_model=SessionResponseSchema, status_code=status.HTTP_201_CREATED)
def create_session(data: SessionCreateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role == UserRole.USER:
        if data.mentor_id is None or data.student_id is not None:
            raise HTTPException(status_code=400, detail="Students must provide mentor_id and must not provide student_id")
        mentor = db.query(User).filter(User.id == data.mentor_id, User.role == UserRole.MENTOR).first()
        student = current_user
    elif current_user.role == UserRole.MENTOR:
        if data.student_id is None or data.mentor_id is not None:
            raise HTTPException(status_code=400, detail="Mentors must provide student_id and must not provide mentor_id")
        mentor = current_user
        student = db.query(User).filter(User.id == data.student_id, User.role == UserRole.USER).first()
        if not student:
            raise HTTPException(status_code=404, detail="Student not found")
    else:
        raise HTTPException(status_code=403, detail="Admins cannot create sessions")

    if not mentor:
        raise HTTPException(status_code=404, detail="Mentor not found")

    check_mentor_approved(mentor.id, db)

    discipline = db.query(Discipline).filter(Discipline.id == data.discipline_id).first()
    if not discipline:
        raise HTTPException(status_code=404, detail="Discipline not found")

    mentor_discipline = check_mentor_discipline(mentor.id, discipline.id, db)
    check_duration(data.datetime_start, data.datetime_end, mentor_discipline.duration_in_minutes)
    check_mentor_working_hours(db, mentor.id, data.datetime_start, data.datetime_end)
    check_session_conflict(db, mentor.id, student.id, data.datetime_start, data.datetime_end)

    new_session = SessionModel(
        mentor_id=mentor.id,
        student_id=student.id,
        discipline_id=discipline.id,
        title=data.title,
        description=data.description,
        repeat=data.repeat,
        status=StatusSession.PENDING,
        price_per_hour=mentor_discipline.price,
        datetime_start=data.datetime_start,
        datetime_end=data.datetime_end,
    )

    try:
        db.add(new_session)
        db.commit()
        db.refresh(new_session)
    except Exception:
        db.rollback()
        raise

    return new_session


@router.get("/me", response_model=list[SessionResponseSchema])
def get_my_sessions(status_filter: StatusSession | None = Query( default=None, alias="status"), upcoming: bool = False, role_filter: str | None = Query(default=None, pattern="^(student|mentor)$"), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    query = db.query(SessionModel).filter(or_(SessionModel.student_id == current_user.id, SessionModel.mentor_id == current_user.id))

    if status_filter:
        query = query.filter(SessionModel.status == status_filter)

    if role_filter == "student":
        query = query.filter(SessionModel.student_id == current_user.id)

    elif role_filter == "mentor":
        query = query.filter(SessionModel.mentor_id == current_user.id)

    if upcoming:
        query = query.filter(SessionModel.datetime_start >= datetime.now())

    return query.order_by(SessionModel.datetime_start.asc()).all()



@router.get("/availability")
def get_availability(mentor_id: int, discipline_id: int, requested_date: date = Query(alias="date"), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != UserRole.USER:
        raise HTTPException(status_code=403, detail="Only students can search for available sessions")

    mentor = (db.query(User).filter(User.id == mentor_id, User.role == UserRole.MENTOR).first())

    if not mentor:
        raise HTTPException(404, "Mentor not found")

    check_mentor_approved(mentor.id, db)

    mentor_discipline = check_mentor_discipline(
        mentor.id,
        discipline_id,
        db
    )

    return build_availability(
        db=db,
        mentor_id=mentor.id,
        student_id=current_user.id,
        requested_date=requested_date,
        duration_minutes=mentor_discipline.duration_in_minutes,
    )



@router.get("/{session_id}", response_model=SessionResponseSchema)
def get_session(session_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = get_session_or_404(session_id, db)
    check_session_access(session, current_user)

    return session


@router.patch("/{session_id}", response_model=SessionResponseSchema)
def update_session(session_id: int, data: SessionUpdateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = get_session_or_404(session_id, db)
    check_session_access(session, current_user)

    if (current_user.role != UserRole.ADMIN and current_user.id != session.mentor_id):
        raise HTTPException(status_code=403, detail="Only the mentor can edit session details")

    if session.status != StatusSession.PENDING:
        raise HTTPException(status_code=400, detail="Only pending sessions can be edited")

    update_data = data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(session, field, value)

    try:
        db.commit()
        db.refresh(session)
    except Exception:
        db.rollback()
        raise

    return session


@router.patch("/{session_id}/status", response_model=SessionResponseSchema)
def update_session_status(session_id: int, data: SessionStatusUpdateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = get_session_or_404(session_id, db)
    check_session_access(session, current_user)

    old_status = session.status
    new_status = data.status
    if old_status == new_status:
        return session

    if current_user.id == session.mentor_id:
        allowed_transitions = {
            StatusSession.PENDING: [StatusSession.CONFIRMED, StatusSession.REJECTED, StatusSession.CANCELED_BY_MENTOR],
            StatusSession.CONFIRMED: [StatusSession.STARTED, StatusSession.CANCELED_BY_MENTOR],
            StatusSession.STARTED: [StatusSession.COMPLETED, StatusSession.NO_SHOW],
        }
        if new_status not in allowed_transitions.get(old_status, []):
            raise HTTPException(status_code=403, detail="Invalid status transition for mentor")

        # Pending bookings reserve the slot already. Re-check conflicts before
        # confirmation to protect against concurrent or manually-created records.
        if new_status == StatusSession.CONFIRMED:
            check_session_conflict(
                db, session.mentor_id, session.student_id,
                session.datetime_start, session.datetime_end,
                exclude_session_id=session.id,
            )

    elif current_user.id == session.student_id:
        allowed_transitions = {
            # Supports accepting/rejecting a proposal created by the mentor,
            # as well as canceling a booking made by the student.
            StatusSession.PENDING: [StatusSession.CONFIRMED, StatusSession.REJECTED, StatusSession.CANCELED_BY_STUDENT],
            StatusSession.CONFIRMED: [StatusSession.CANCELED_BY_STUDENT],
        }
        if new_status not in allowed_transitions.get(old_status, []):
            raise HTTPException(status_code=403, detail="Invalid status transition for student")

    elif current_user.role == UserRole.ADMIN:
        if new_status not in set(StatusSession):
            raise HTTPException(status_code=400, detail="Invalid session status")
    else:
        raise HTTPException(status_code=403, detail="Not allowed")

    session.status = new_status
    try:
        db.commit()
        db.refresh(session)
    except Exception:
        db.rollback()
        raise

    return session


@router.patch("/{session_id}/reschedule", response_model=SessionResponseSchema)
def reschedule_session(session_id: int, data: SessionRescheduleSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = get_session_or_404(session_id, db)
    check_session_access(session, current_user)
    
    if (current_user.role != UserRole.ADMIN and current_user.id != session.mentor_id):
        raise HTTPException(status_code=403, detail="Only the mentor can reschedule the session")

    if session.status not in [StatusSession.PENDING, StatusSession.CONFIRMED]:
        raise HTTPException(status_code=400, detail="This session cannot be rescheduled")

    check_session_conflict(
        db,
        session.mentor_id,
        session.student_id,
        data.datetime_start,
        data.datetime_end,
        exclude_session_id=session.id
    )

    mentor_discipline = check_mentor_discipline(
        session.mentor_id,
        session.discipline_id,
        db
    )

    check_duration(
        data.datetime_start,
        data.datetime_end,
        mentor_discipline.duration_in_minutes
    )

    check_mentor_working_hours(
        db,
        session.mentor_id,
        data.datetime_start,
        data.datetime_end
    )

    session.datetime_start = data.datetime_start
    session.datetime_end = data.datetime_end
    session.status = StatusSession.PENDING

    try:
        db.commit()
        db.refresh(session)
    except Exception:
        db.rollback()
        raise

    return session



@router.delete("/{session_id}")
def delete_session(session_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = get_session_or_404(session_id, db)
    check_session_access(session, current_user)
    if (current_user.role != UserRole.ADMIN and current_user.id != session.mentor_id):
        raise HTTPException(status_code=403, detail="Only the mentor can delete a proposal")

    if session.status != StatusSession.PENDING:
        raise HTTPException(status_code=400, detail="Only pending sessions can be deleted")

    try:
        db.delete(session)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return { "detail": "Session deleted successfully" }
