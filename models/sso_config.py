from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from database import Base


class SsoConfig(Base):
    __tablename__ = "sso_configs"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True)

    # Set by the 5dot team from the customer IT department's IdP app registration.
    issuer = Column(String, nullable=False)          # e.g. "https://acme.okta.com" or "https://login.microsoftonline.com/<tenant>/v2.0"
    client_id = Column(String, nullable=False)
    client_secret = Column(String, nullable=False)

    # Populated once via OIDC discovery (GET {issuer}/.well-known/openid-configuration)
    # and cached here so every login doesn't re-fetch it.
    authorization_endpoint = Column(String, nullable=True)
    token_endpoint = Column(String, nullable=True)
    jwks_uri = Column(String, nullable=True)

    is_active = Column(Boolean, nullable=False, default=True)

    organization = relationship("Organization", back_populates="sso_config")
