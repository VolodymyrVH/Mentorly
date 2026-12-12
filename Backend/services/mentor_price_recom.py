from datetime import date, datetime, time
from decimal import Decimal
from sqlalchemy.orm import Session
from models.users import User, UserRole
from models.mentors import MentorDiscipline, MentorProfiles
from models.languages import MentorLanguage, Language
from models.disciplines import Discipline
from services.availability_service import build_availability


def get_mentor_recommendations(db: Session, student_id: int, discipline_id: int, requested_date: date, requested_time: time, max_budget: Decimal, language_id: int,):
    discipline = db.query(Discipline).filter(Discipline.id == discipline_id).first()
    if not discipline:
        return []

    language = db.query(Language).filter(Language.id == language_id).first()
    if not language:
        return []

    mentors = (db.query(User, MentorDiscipline, MentorProfiles).join(MentorDiscipline, MentorDiscipline.mentor_id == User.id).join(MentorProfiles, MentorProfiles.mentor_id == User.id)
        .filter(User.role == UserRole.MENTOR, MentorDiscipline.discipline_id == discipline_id, MentorProfiles.approval_status.is_(True),).all())

    requested_datetime = datetime.combine(requested_date, requested_time)
    recommendations = []

    for mentor, mentor_discipline, profile in mentors:
        discipline_score = 1

        has_language = (db.query(MentorLanguage).filter(MentorLanguage.mentor_id == mentor.id, MentorLanguage.language_id == language_id).first()is not None)
        language_score = int(has_language)

        budget_score = int(mentor_discipline.price <= max_budget)

        availability = build_availability(
            db=db,
            mentor_id=mentor.id,
            student_id=student_id,
            requested_date=requested_date,
            duration_minutes=mentor_discipline.duration_in_minutes,
        )

        requested_slot_available = any(datetime.fromisoformat(slot["datetime_start"])== requested_datetime for slot in availability["available_slots"])

        availability_score = int(requested_slot_available)

        match_score = (discipline_score * 0.4 + availability_score * 0.3 + budget_score * 0.2 + language_score * 0.1)

        recommendations.append({
            "mentor_id": mentor.id,
            "firstname": mentor.firstname,
            "lastname": mentor.lastname,
            "profile_picture": mentor.profile_picture,

            "bio": profile.bio,
            "degree": profile.degree,
            "experience_years": profile.experience_years,
            "rating": profile.rating,
            "review_count": profile.review_count,

            "discipline_id": discipline.id,
            "discipline_name": discipline.name,

            "price": mentor_discipline.price,
            "duration_in_minutes": mentor_discipline.duration_in_minutes,

            "language_id": language.id,
            "language_name": language.name,

            "available_slots": availability["available_slots"],

            "scores": {
                "discipline": discipline_score,
                "availability": availability_score,
                "budget": budget_score,
                "language": language_score,
            },

            "match_score": round(match_score * 100, 1),
        })

    recommendations.sort(key=lambda item: (item["match_score"], item["rating"] or 0), reverse=True)

    return recommendations
