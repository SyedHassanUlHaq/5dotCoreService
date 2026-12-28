from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, func
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)
    phone_number = Column(String, nullable=True)
    name = Column(String, nullable=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=True)   # nullable for OAuth-only users
    avatar_color = Column(String, nullable=True, default="#E91E8C")
    plan = Column(String, nullable=False, default="free")
    scans_used_this_month = Column(Integer, nullable=False, default=0)
    plan_reset_date = Column(DateTime(timezone=True), nullable=True)
    accuracy_rate = Column(Float, nullable=False, default=94.2)
    apple_sub = Column(String, unique=True, nullable=True, index=True)
    push_token = Column(String, nullable=True)   # Expo push token
    is_active = Column(Boolean, nullable=False, default=True)
    deactivated_at = Column(DateTime(timezone=True), nullable=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)   # Enterprise SSO/SCIM members only
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    organization = relationship("Organization", back_populates="members")
    payments = relationship("Payment", back_populates="user", cascade="all, delete-orphan")
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    scans = relationship("DetectionRequest", back_populates="user", cascade="all, delete-orphan")
    feedback = relationship("Feedback", back_populates="user", cascade="all, delete-orphan")
    subscription = relationship("Subscription", back_populates="user", uselist=False, cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")
    crash_reports = relationship("CrashReport", back_populates="user")
    bug_reports = relationship("BugReport", back_populates="user")
