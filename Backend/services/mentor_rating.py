from sqlalchemy.orm import Session
from sqlalchemy import func
from models.reviews import Review
from models.mentors import MentorProfiles


DEFAULT_PLATFORM_RATING = 4.7
DEFAULT_MIN_REVIEWS = 5


def calculate_mentor_rating(db: Session, mentor_id: int, min_reviews: int = DEFAULT_MIN_REVIEWS,):
    stats = db.query(func.avg(Review.rating), func.count(Review.id)).filter(Review.mentor_id == mentor_id).first()

    average_rating = float(stats[0]) if stats[0] is not None else 0.0
    review_count = int(stats[1] or 0)

    platform_stats = db.query(func.avg(Review.rating)).scalar()

    platform_rating = (float(platform_stats)
        if platform_stats is not None
        else DEFAULT_PLATFORM_RATING
    )

    weighted_rating = ((average_rating * review_count + platform_rating * min_reviews) / (review_count + min_reviews))

    profile = db.query(MentorProfiles).filter(MentorProfiles.mentor_id == mentor_id).first()

    if profile:
        profile.rating = round(weighted_rating, 1)
        profile.review_count = review_count
        db.commit()

    return {
        "mentor_id": mentor_id,
        "average_rating": round(average_rating, 2),
        "weighted_rating": round(weighted_rating, 2),
        "review_count": review_count,
        "platform_rating": round(platform_rating, 2),
        "min_reviews": min_reviews,
    }
