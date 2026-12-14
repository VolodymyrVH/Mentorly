from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from core.database import get_db
from api.auth import get_current_user
from models.users import User, UserRole
from models.reviews import Review
from schemas.reviews import ReviewCreateSchema, ReviewUpdateSchema, ReviewResponseSchema
from services.mentor_rating import calculate_mentor_rating


router = APIRouter(prefix="/reviews", tags=["reviews"])


def require_role(current_user: User, role: UserRole):
    if current_user.role != role and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="You do not have permission")


@router.get("/mentor/{mentor_id}", response_model=list[ReviewResponseSchema])
def get_mentor_reviews(mentor_id: int, db: Session = Depends(get_db)):
    mentor = db.query(User).filter(User.id == mentor_id, User.role == UserRole.MENTOR).first()

    if not mentor:
        raise HTTPException(404, "Mentor not found")

    return db.query(Review).filter(Review.mentor_id == mentor_id).order_by(Review.created_at.desc()).all()


@router.get("/me", response_model=list[ReviewResponseSchema])
def get_my_reviews(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(Review).filter(Review.student_id == current_user.id).order_by(Review.created_at.desc()).all()


@router.post("/", response_model=ReviewResponseSchema, status_code=status.HTTP_201_CREATED)
def create_review(data: ReviewCreateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_role(current_user, UserRole.USER)

    mentor = db.query(User).filter(User.id == data.mentor_id, User.role == UserRole.MENTOR).first()

    if not mentor:
        raise HTTPException(404, "Mentor not found")

    if mentor.id == current_user.id:
        raise HTTPException(400, "You cannot review yourself")

    review = Review(
        student_id=current_user.id,
        mentor_id=mentor.id,
        rating=data.rating,
        comment=data.comment
    )

    db.add(review)
    db.commit()
    db.refresh(review)
    calculate_mentor_rating(db, mentor.id)

    return review


@router.patch("/{review_id}", response_model=ReviewResponseSchema)
def update_review(review_id: int, data: ReviewUpdateSchema, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    review = db.query(Review).filter(Review.id == review_id).first()

    if not review:
        raise HTTPException(404, "Review not found")

    if (current_user.id != review.student_id and current_user.role != UserRole.ADMIN):
        raise HTTPException(403, "You cannot edit this review")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(review, field, value)

    db.commit()
    db.refresh(review)

    return review


@router.delete("/{review_id}")
def delete_review(review_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    review = db.query(Review).filter(Review.id == review_id).first()

    if not review:
        raise HTTPException(404, "Review not found")

    if (current_user.id != review.student_id and current_user.role != UserRole.ADMIN):
        raise HTTPException(403, "You cannot delete this review")

    db.delete(review)
    db.commit()
    calculate_mentor_rating(db, review.mentor_id)

    return {"detail": "Review deleted successfully"}