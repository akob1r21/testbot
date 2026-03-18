from sqlalchemy import Column, Integer, BigInteger, String, Text, Boolean, ForeignKey, DateTime
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .engine import Base

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(BigInteger, unique=True, index=True, nullable=False)
    full_name = Column(String(100), nullable=False)
    phone = Column(String(20), nullable=False)
    role = Column(String(20), default="student")  # admin, student
    
    submissions = relationship("Submission", back_populates="user")

class Homework(Base):
    __tablename__ = "homeworks"
    
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=True) # E.g. "Homework March 7th 1"
    description = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    submissions = relationship("Submission", back_populates="homework", cascade="all, delete-orphan")
    questions = relationship("HomeworkQuestion", back_populates="homework", cascade="all, delete-orphan")

class HomeworkQuestion(Base):
    __tablename__ = "homework_questions"
    
    id = Column(Integer, primary_key=True, index=True)
    homework_id = Column(Integer, ForeignKey("homeworks.id"), nullable=False)
    question_tj = Column(Text, nullable=False)
    question_ru = Column(Text, nullable=False)
    question_en = Column(Text, nullable=False)
    
    homework = relationship("Homework", back_populates="questions")

class Submission(Base):
    __tablename__ = "submissions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    homework_id = Column(Integer, ForeignKey("homeworks.id"), nullable=False)
    code_text = Column(Text, nullable=False)
    
    ai_score = Column(Integer, nullable=True)
    ai_questions = Column(Text, nullable=True) # JSON strictly: list of questions
    student_answers = Column(Text, nullable=True) # JSON strictly: dict answers/time
    final_analysis = Column(Text, nullable=True)
    status = Column(String(30), default="pending") # pending, questioning, completed
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    user = relationship("User", back_populates="submissions")
    homework = relationship("Homework", back_populates="submissions")
