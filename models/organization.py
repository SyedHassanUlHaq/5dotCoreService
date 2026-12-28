from sqlalchemy import Column, Integer, String, Boolean, DateTime, func
from sqlalchemy.orm import relationship
from database import Base


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    domain = Column(String, unique=True, index=True, nullable=False)   # e.g. "acme.com" — the Enterprise customer's email domain
    sso_enabled = Column(Boolean, nullable=False, default=False)
    scim_token_hash = Column(String, nullable=True)   # sha256 of the bearer token given to the customer's IdP; see utils/jwt.py hash_token
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    members = relationship("User", back_populates="organization")
    sso_config = relationship("SsoConfig", back_populates="organization", uselist=False, cascade="all, delete-orphan")
