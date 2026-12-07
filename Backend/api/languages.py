from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from core.database import get_db
from api.auth import get_current_user
from models.users import User, UserRole
from models.languages import Language, MentorLanguage
from schemas.languages import LanguageCreateSchema, LanguageResponseSchema, MentorLanguageCreateSchema, MentorLanguageResponseSchema


router = APIRouter(prefix="/languages", tags=["languages"])


def require_role(current_user: User, role: UserRole):
    if current_user.role != role and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="You do not have permission")


@router.get("/", response_model=list[LanguageResponseSchema])
def get_languages(db: Session = Depends(get_db)):
    return db.query(Language).order_by(Language.name).all()


@router.post("/", response_model=LanguageResponseSchema, status_code=status.HTTP_201_CREATED)
def create_language(data: LanguageCreateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_role(current_user, UserRole.ADMIN)

    name = data.name.strip()

    if not name:
        raise HTTPException(400, "Language name cannot be empty")

    existing = db.query(Language).filter(Language.name.ilike(name)).first()

    if existing:
        raise HTTPException(409, "Language already exists")

    language = Language(name=name)

    db.add(language)
    db.commit()
    db.refresh(language)

    return language


@router.delete("/{language_id}")
def delete_language(language_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_role(current_user, UserRole.ADMIN)

    language = db.query(Language).filter(Language.id == language_id).first()

    if not language:
        raise HTTPException(404, "Language not found")

    db.delete(language)
    db.commit()

    return {"detail": "Language deleted successfully"}


@router.get("/mentor-languages/{mentor_id}", response_model=list[MentorLanguageResponseSchema])
def get_mentor_languages(mentor_id: int, db: Session = Depends(get_db)):
    mentor = db.query(User).filter(User.id == mentor_id, User.role == UserRole.MENTOR).first()

    if not mentor:
        raise HTTPException(404, "Mentor not found")

    return db.query(MentorLanguage).filter(MentorLanguage.mentor_id == mentor_id).all()


@router.post("/mentor-languages/",response_model=MentorLanguageResponseSchema,status_code=status.HTTP_201_CREATED)
def add_mentor_language(data: MentorLanguageCreateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_role(current_user, UserRole.MENTOR)

    language = db.query(Language).filter(Language.id == data.language_id).first()

    if not language:
        raise HTTPException(404, "Language not found")

    existing = db.query(MentorLanguage).filter(MentorLanguage.mentor_id == current_user.id, MentorLanguage.language_id == data.language_id).first()

    if existing:
        raise HTTPException(409, "Language already added")

    mentor_language = MentorLanguage(
        mentor_id=current_user.id,
        language_id=data.language_id
    )

    db.add(mentor_language)
    db.commit()
    db.refresh(mentor_language)

    return mentor_language


@router.delete("/mentor-languages/{language_id}")
def delete_mentor_language(language_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_role(current_user, UserRole.MENTOR)

    mentor_language = db.query(MentorLanguage).filter(MentorLanguage.mentor_id == current_user.id, MentorLanguage.language_id == language_id).first()

    if not mentor_language:
        raise HTTPException(404, "Mentor language not found")

    db.delete(mentor_language)
    db.commit()

    return {"detail": "Language removed from mentor profile"}

