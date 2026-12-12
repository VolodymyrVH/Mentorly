from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from datetime import date, time
from decimal import Decimal
from schemas.mentors import *
from models.users import User, UserRole
from models.disciplines import Discipline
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
