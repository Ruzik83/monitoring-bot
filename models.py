# models.py
from sqlalchemy import (
    Column, Integer, BigInteger, String, DateTime, func, UniqueConstraint
)
from sqlalchemy.orm import declarative_base 
from sqlalchemy import Column, Integer, String, TIMESTAMP

Base = declarative_base()

class MemberEvent(Base):
    __tablename__ = "member_events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(Integer, nullable=False)
    full_name = Column(String, nullable=True)
    chat_id = Column(Integer, nullable=False)
    joined_at = Column(TIMESTAMP, nullable=False)
    left_at = Column(TIMESTAMP, nullable=True)
    duration_seconds = Column(Integer, nullable=True)

class HourlyStat(Base):
    __tablename__ = "hourly_stats"
    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(Integer, nullable=False)
    hour_start = Column(DateTime, nullable=False)  # UTC datetime
    joins = Column(Integer, default=0)

class DailyReportLog(Base):
    __tablename__ = "daily_reports"
    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(BigInteger, nullable=False)
    date = Column(DateTime(timezone=True), nullable=False)  # day start (UTC)
    generated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    report_text = Column(String, nullable=False)

#bu bot bahodirov rozimurod tomonidan ishlab chiqilgan

class ReportOwner(Base):
    __tablename__ = "report_owner"
    chat_id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, nullable=False)
