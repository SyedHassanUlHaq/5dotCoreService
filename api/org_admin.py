import os
import secrets

from fastapi import APIRouter, Depends
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy.orm import Session

from database import get_db
from models.organization import Organization
from utils.errors import AppError
from utils.jwt import hash_token

router = APIRouter()
security = HTTPBasic()

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")


def _require_admin(credentials: HTTPBasicCredentials = Depends(security)) -> None:
    valid = bool(
        ADMIN_USERNAME and ADMIN_PASSWORD
        and secrets.compare_digest(credentials.username, ADMIN_USERNAME)
        and secrets.compare_digest(credentials.password, ADMIN_PASSWORD)
    )
    if not valid:
        raise AppError("UNAUTHORIZED", "Invalid admin credentials.", 401)


# Everything else about an Organization/SsoConfig (name, domain, OIDC issuer/
# client id/secret, sso_enabled) is set directly through the SQLAdmin panel —
# this is the one thing that needs a generated-and-shown-once secret instead
# of a plain editable field, same reasoning as refresh tokens in utils/jwt.py.
@router.post("/{organization_id}/scim-token/rotate")
def rotate_scim_token(
    organization_id: int,
    db: Session = Depends(get_db),
    _admin: None = Depends(_require_admin),
):
    org = db.query(Organization).filter(Organization.id == organization_id).first()
    if not org:
        raise AppError("NOT_FOUND", "Organization not found.", 404)

    raw_token = secrets.token_urlsafe(32)
    org.scim_token_hash = hash_token(raw_token)
    db.commit()

    return {"scimToken": raw_token, "message": "Store this now — it will not be shown again."}
