from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from datetime import date, time
from decimal import Decimal
from schemas.mentors import *
from models.users import User, UserRole
from models.disciplines import Discipline
from models.languages import Language, MentorLanguage
from services.availability_service import build_availability
from models.mentors import *
from core.database import get_db
from api.auth import get_current_user
from services.mentor_rating import calculate_mentor_rating
from services.mentor_price_recom import get_mentor_recommendations


router = APIRouter(prefix="/mentor", tags=["tags"])


@router.get("/mentor-disciplines/mentor/{mentor_id}", response_model=list[MentorDisciplineResponseSchema])
def get_all_mentor_discipline_by_mentor_id(mentor_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.id != mentor_id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    mentor_disciplines = (
        db.query(
            MentorDiscipline.id,
            MentorDiscipline.mentor_id,
            MentorDiscipline.discipline_id,
            Discipline.name.label("discipline_name"),
            MentorDiscipline.price,
            MentorDiscipline.duration_in_minutes
        )
        .join(
            Discipline,
            MentorDiscipline.discipline_id == Discipline.id
        )
        .filter(MentorDiscipline.mentor_id == mentor_id)
        .all()
    )

    return mentor_disciplines


@router.post("/", response_model=MentorDisciplineResponseSchema, status_code=201)
def create_mentor_discipline(data: MentorDisciplineCreateSchema,db: Session = Depends(get_db),current_user: User = Depends(get_current_user)):
    if current_user.id != data.mentor_id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    mentor = db.query(User).filter(User.id == data.mentor_id).first()
    if not mentor:
        raise HTTPException(status_code=404, detail="Mentor not found")
    if mentor.role != UserRole.MENTOR:
        raise HTTPException(status_code=400, detail="User is not a mentor")

    discipline = db.query(Discipline).filter(Discipline.id == data.discipline_id).first()
    if not discipline:
        raise HTTPException(status_code=404, detail="Discipline not found")

    existing = db.query(MentorDiscipline).filter(
        MentorDiscipline.mentor_id == data.mentor_id,
        MentorDiscipline.discipline_id == data.discipline_id
    ).first()
    if existing:
        raise HTTPException(status_code=409,detail="Mentor already teaches this discipline")

    mentor_discipline = MentorDiscipline(
        mentor_id=data.mentor_id,
        discipline_id=data.discipline_id,
        price=data.price,
        duration_in_minutes=data.duration_in_minutes
    )

    db.add(mentor_discipline)
    db.commit()
    db.refresh(mentor_discipline)

    return {
        "id": mentor_discipline.id,
        "mentor_id": mentor_discipline.mentor_id,
        "discipline_id": mentor_discipline.discipline_id,
        "discipline_name": discipline.name,
        "price": mentor_discipline.price,
        "duration_in_minutes": mentor_discipline.duration_in_minutes
    }


@router.patch("/{mentor_discipline_id}",response_model=MentorDisciplineResponseSchema)
def update_mentor_discipline(mentor_discipline_id: int, data: MentorDisciplineUpdateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    mentor_discipline = db.query(MentorDiscipline).filter(MentorDiscipline.id == mentor_discipline_id).first()
    if not mentor_discipline:
        raise HTTPException(status_code=404, detail="Mentor discipline not found")

    if (current_user.id != mentor_discipline.mentor_id and current_user.role != UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="Not enough permissions")

    update_data = data.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(status_code=400, detail="No data provided for update")

    for key, value in update_data.items():
        setattr(mentor_discipline, key, value)

    db.commit()
    db.refresh(mentor_discipline)

    return {
        "id": mentor_discipline.id,
        "mentor_id": mentor_discipline.mentor_id,
        "discipline_id": mentor_discipline.discipline_id,
        "discipline_name": mentor_discipline.discipline.name,
        "price": mentor_discipline.price,
        "duration_in_minutes": mentor_discipline.duration_in_minutes
    }


@router.delete("/{mentor_discipline_id}")
def delete_mentor_discipline(mentor_discipline_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    mentor_discipline = db.query(MentorDiscipline).filter(MentorDiscipline.id == mentor_discipline_id).first()
    if not mentor_discipline:
        raise HTTPException(status_code=404,detail="Mentor discipline not found")

    if (current_user.id != mentor_discipline.mentor_id and current_user.role != UserRole.ADMIN):
        raise HTTPException(status_code=403,detail="Not enough permissions")

    db.delete(mentor_discipline)
    db.commit()

    return {"detail": "Mentor discipline deleted successfully"}


@router.get("/mentor-profiles/{mentor_id}",response_model=MentorProfileResponseSchema)
def get_mentor_profile(mentor_id: int,db: Session = Depends(get_db)):
    return get_mentor_profile_data(mentor_id, db)


def get_mentor_profile_data(mentor_id: int, db: Session):
    profile = (
        db.query(
            MentorProfiles.id,
            MentorProfiles.mentor_id,
            User.firstname,
            User.lastname,
            User.email,
            User.profile_picture,
            MentorProfiles.bio,
            MentorProfiles.degree,
            MentorProfiles.experience_years,
            MentorProfiles.rating,
            MentorProfiles.review_count,
            MentorProfiles.approval_status
        )
        .join(User, MentorProfiles.mentor_id == User.id)
        .filter(MentorProfiles.mentor_id == mentor_id)
        .first()
    )

    if not profile:
        raise HTTPException(status_code=404, detail="Mentor profile not found")

    return dict(profile._mapping)


@router.post("/mentor-profiles/", response_model=MentorProfileResponseSchema, status_code=201)
def create_mentor_profile(data: MentorProfileCreateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != UserRole.MENTOR:
        raise HTTPException(status_code=403, detail="Only mentors can create mentor profiles")

    existing_profile = db.query(MentorProfiles).filter(MentorProfiles.mentor_id == current_user.id).first()
    if existing_profile:
        raise HTTPException(status_code=409, detail="Mentor profile already exists")

    mentor_profile = MentorProfiles(
        mentor_id=current_user.id,
        bio=data.bio,
        degree=data.degree,
        experience_years=data.experience_years,
        rating=0,
        review_count=0,
        approval_status=False
    )

    db.add(mentor_profile)
    db.commit()
    db.refresh(mentor_profile)

    return get_mentor_profile_data(mentor_profile.mentor_id, db)


@router.patch("/mentor-profiles/me", response_model=MentorProfileResponseSchema)
def update_mentor_profile(data: MentorProfileUpdateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    mentor_profile_db = db.query(MentorProfiles).filter(MentorProfiles.mentor_id == current_user.id).first()
    if not mentor_profile_db:
        raise HTTPException(status_code=404, detail="Mentor profile not found")

    if current_user.role != UserRole.MENTOR:
        raise HTTPException(status_code=403, detail="Only mentors can update their profiles")

    update_data = data.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No data provided")

    for key, value in update_data.items():
        setattr(mentor_profile_db, key, value)

    mentor_profile_db.approval_status = False

    db.commit()

    return get_mentor_profile_data(current_user.id, db)


@router.patch("/mentor-profiles/{mentor_id}/approval", response_model=MentorProfileResponseSchema)
def update_mentor_approval_status(mentor_id: int, user_approval: MentorProfileApprovalSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    mentor_profile_db = db.query(MentorProfiles).filter(MentorProfiles.mentor_id == mentor_id).first()

    if not mentor_profile_db:
        raise HTTPException(status_code=404, detail="Mentor profile not found")

    mentor_profile_db.approval_status = user_approval.approval_status

    db.commit()

    return get_mentor_profile_data(mentor_id, db)


@router.delete("/mentor-profiles/{mentor_id}", status_code=204)
def delete_mentor_profile(mentor_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if (current_user.role != UserRole.ADMIN and current_user.id != mentor_id):
        raise HTTPException(status_code=403, detail="Not authorized to delete this profile")

    mentor_profile_db = db.query(MentorProfiles).filter(MentorProfiles.mentor_id == mentor_id).first()

    if not mentor_profile_db:
        raise HTTPException(status_code=404, detail="Mentor profile not found")

    db.delete(mentor_profile_db)
    db.commit()

    return None


@router.get("/rating/{mentor_id}")
def get_mentor_rating(mentor_id: int, db: Session = Depends(get_db),):
    mentor = db.query(User).filter(User.id == mentor_id, User.role == UserRole.MENTOR).first()
    if not mentor:
        raise HTTPException(404, "Mentor not found")

    return calculate_mentor_rating(db, mentor_id)



@router.get("/")
def list_mentors(discipline_id: int | None = None, language_id: int | None = None, max_budget: Decimal | None = Query(default=None, gt=0), min_rating: Decimal | None = Query(default=None, ge=0, le=5), 
                 search: str | None = Query(default=None, min_length=1, max_length=100), requested_date: date | None = Query(default=None, alias="date"), requested_time: time | None = Query(default=None, alias="time"), 
                 limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db), current_user: User = Depends(get_current_user),):
    if current_user.role != UserRole.USER:
        raise HTTPException(status_code=403, detail="Only students can browse mentors")

    if (requested_date is None) != (requested_time is None):
        raise HTTPException(status_code=400, detail="Provide both date and time, or neither")
    if requested_date is not None and discipline_id is None:
        raise HTTPException(status_code=400, detail="discipline_id is required when filtering by date and time")
    if requested_time is not None and (requested_time.second != 0 or requested_time.microsecond != 0 or requested_time.minute not in (0, 30)):
        raise HTTPException(status_code=400, detail="Time must be in HH:MM format and start on a 30-minute interval")

    query = (db.query(User, MentorProfiles).join(MentorProfiles, MentorProfiles.mentor_id == User.id).filter(User.role == UserRole.MENTOR, MentorProfiles.approval_status.is_(True)))

    if discipline_id is not None:
        query = query.filter(User.id.in_(db.query(MentorDiscipline.mentor_id).filter(MentorDiscipline.discipline_id == discipline_id)))
    else:
        query = query.filter(User.id.in_(db.query(MentorDiscipline.mentor_id)))
    if language_id is not None:
        query = query.filter(User.id.in_(db.query(MentorLanguage.mentor_id).filter(MentorLanguage.language_id == language_id)))
    if max_budget is not None:
        budget_query = db.query(MentorDiscipline.mentor_id).filter(MentorDiscipline.price <= max_budget)
        if discipline_id is not None:
            budget_query = budget_query.filter(MentorDiscipline.discipline_id == discipline_id)
        query = query.filter(User.id.in_(budget_query))
    if min_rating is not None:
        query = query.filter(MentorProfiles.rating >= min_rating)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(or_(User.firstname.ilike(term), User.lastname.ilike(term), MentorProfiles.bio.ilike(term), MentorProfiles.degree.ilike(term)))

    candidates = query.order_by(MentorProfiles.rating.desc(), MentorProfiles.review_count.desc(), User.id.asc()).all()
    results = []

    for mentor, profile in candidates:
        if requested_date is not None and requested_time is not None:
            availability = build_availability(
                db=db,
                mentor_id=mentor.id,
                student_id=current_user.id,
                requested_date=requested_date,
                duration_minutes=(db.query(MentorDiscipline.duration_in_minutes).filter(MentorDiscipline.mentor_id == mentor.id, MentorDiscipline.discipline_id == discipline_id).scalar()),
            )
            requested_start = f"{requested_date.isoformat()}T{requested_time.strftime('%H:%M:%S')}"
            if not any(slot["datetime_start"] == requested_start for slot in availability["available_slots"]):
                continue

        discipline_query = db.query(MentorDiscipline, Discipline).join(Discipline, MentorDiscipline.discipline_id == Discipline.id).filter(MentorDiscipline.mentor_id == mentor.id)
        if discipline_id is not None:
            discipline_query = discipline_query.filter(MentorDiscipline.discipline_id == discipline_id)
        if max_budget is not None:
            discipline_query = discipline_query.filter(MentorDiscipline.price <= max_budget)
        disciplines = discipline_query.all()

        language_rows = (db.query(Language.id, Language.name).join(MentorLanguage, MentorLanguage.language_id == Language.id).filter(MentorLanguage.mentor_id == mentor.id).order_by(Language.name).all())

        results.append({
            "mentor_id": mentor.id,
            "firstname": mentor.firstname,
            "lastname": mentor.lastname,
            "profile_picture": mentor.profile_picture,
            "bio": profile.bio,
            "degree": profile.degree,
            "experience_years": profile.experience_years,
            "rating": profile.rating,
            "review_count": profile.review_count,
            "disciplines": [
                {"discipline_id": item.id, "discipline_name": discipline.name,
                 "price": item.price, "duration_in_minutes": item.duration_in_minutes}
                for item, discipline in disciplines
            ],
            "languages": [{"language_id": language.id, "language_name": language.name} for language in language_rows],
        })

    total = len(results)
    return {"total": total, "limit": limit, "offset": offset, "mentors": results[offset:offset + limit]}


@router.get("/recommendations")
def recommend_mentors(discipline_id: int, language_id: int, requested_date: date = Query(alias="date"), requested_time: time = Query(alias="time"), max_budget: Decimal = Query(gt=0),  db: Session = Depends(get_db), current_user: User = Depends(get_current_user),):
    if current_user.role != UserRole.USER:
        raise HTTPException(status_code=403, detail="Only students can request mentor recommendations")

    if requested_time.second != 0 or requested_time.microsecond != 0:
        raise HTTPException(status_code=400, detail="Time must be specified in HH:MM format")

    if requested_time.minute not in (0, 30):
        raise HTTPException(status_code=400, detail="Time must start at a 30-minute interval")

    recommendations = get_mentor_recommendations(
        db=db,
        student_id=current_user.id,
        discipline_id=discipline_id,
        requested_date=requested_date,
        requested_time=requested_time,
        max_budget=max_budget,
        language_id=language_id,
    )

    return {"total": len(recommendations), "recommendations": recommendations,}
