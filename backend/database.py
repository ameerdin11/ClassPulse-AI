import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing in your .env file.")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class Student(Base):
    __tablename__ = "students"

    student_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    class_id: Mapped[str] = mapped_column(String(60), nullable=False)


class Assessment(Base):
    __tablename__ = "assessments"

    assessment_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    class_id: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    assessment_date: Mapped[str] = mapped_column(String(20), nullable=False)
    max_marks: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    enrolled_count: Mapped[int] = mapped_column(Integer, nullable=True)


class AssessmentResult(Base):
    __tablename__ = "assessment_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.assessment_id"), nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("students.student_id"), nullable=False)
    marks: Mapped[float] = mapped_column(Float, nullable=False)
    percentage: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)  # Neutral categories only


class ApprovedHistory(Base):
    __tablename__ = "approved_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.assessment_id"), nullable=False, unique=True)
    approved_by: Mapped[str] = mapped_column(String(120), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    average_marks: Mapped[float] = mapped_column(Float, nullable=False)
    average_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    needs_support_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    on_track_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    strong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class TeachingAction(Base):
    __tablename__ = "teaching_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.assessment_id"), nullable=False)
    action_note: Mapped[str] = mapped_column(Text, nullable=False)
    observed_outcome: Mapped[str] = mapped_column(Text, nullable=True)


def init_db():
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    init_db()
    print("Connected to PostgreSQL and created all 5 ClassPulse AI tables!")
