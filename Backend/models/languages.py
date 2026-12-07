from sqlalchemy import Column, Integer, String, ForeignKey, UniqueConstraint

from core.database import Base


class Language(Base):
    __tablename__ = "languages"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)


class MentorLanguage(Base):
    __tablename__ = "mentor_languages"

    id = Column(Integer, primary_key=True, index=True)
    mentor_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    language_id = Column(Integer, ForeignKey("languages.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (UniqueConstraint("mentor_id", "language_id", name="uq_mentor_language"),)