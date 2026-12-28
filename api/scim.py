import re

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from database import get_db
from models.organization import Organization
from models.user import User
from schemas.scim import ScimPatchRequest, ScimUserWrite
from utils.errors import AppError
from utils.jwt import hash_token

router = APIRouter()
bearer = HTTPBearer()

SCIM_USER_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:User"
# Okta/Azure AD send this exact shape when checking whether a user already
# exists before creating one — this is the one filter form that actually
# matters in practice, so that's all this parses.
_USERNAME_FILTER_RE = re.compile(r'userName\s+eq\s+"([^"]+)"', re.IGNORECASE)


def get_scim_organization(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> Organization:
    token_hash = hash_token(credentials.credentials)
    org = db.query(Organization).filter(Organization.scim_token_hash == token_hash).first()
    if not org:
        raise AppError("UNAUTHORIZED", "Invalid SCIM bearer token.", 401)
    return org


def _scim_user(user: User) -> dict:
    display_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or user.name or user.email
    return {
        "schemas": [SCIM_USER_SCHEMA],
        "id": str(user.id),
        "userName": user.email,
        "name": {"givenName": user.first_name, "familyName": user.last_name, "formatted": display_name},
        "emails": [{"value": user.email, "type": "work", "primary": True}],
        "active": user.is_active,
        "meta": {
            "resourceType": "User",
            "created": user.created_at.isoformat() if user.created_at else None,
        },
    }


def _get_org_user(db: Session, org: Organization, user_id: str) -> User:
    try:
        uid = int(user_id)
    except ValueError:
        raise AppError("NOT_FOUND", "User not found.", 404)
    user = db.query(User).filter(User.id == uid, User.organization_id == org.id).first()
    if not user:
        raise AppError("NOT_FOUND", "User not found.", 404)
    return user


@router.get("/ServiceProviderConfig")
def service_provider_config():
    # Okta/Azure AD's "Test API Credentials" step queries this before it'll
    # let you save the SCIM app connector — needs to exist and look sane,
    # even though nothing here is actually configurable per-org.
    return {
        "schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServiceProviderConfig"],
        "patch": {"supported": True},
        "bulk": {"supported": False, "maxOperations": 0, "maxPayloadSize": 0},
        "filter": {"supported": True, "maxResults": 200},
        "changePassword": {"supported": False},
        "sort": {"supported": False},
        "etag": {"supported": False},
        "authenticationSchemes": [{
            "type": "oauthbearertoken",
            "name": "OAuth Bearer Token",
            "description": "Authentication scheme using a bearer token issued per organization.",
        }],
    }


@router.get("/Users")
def list_users(
    startIndex: int = Query(1, ge=1),
    count: int = Query(100, ge=1, le=200),
    filter: str | None = Query(None),
    org: Organization = Depends(get_scim_organization),
    db: Session = Depends(get_db),
):
    query = db.query(User).filter(User.organization_id == org.id)

    match = _USERNAME_FILTER_RE.search(filter) if filter else None
    if match:
        query = query.filter(User.email == match.group(1))

    total = query.count()
    rows = query.order_by(User.id).offset(startIndex - 1).limit(count).all()

    return {
        "schemas": ["urn:ietf:params:scim:api:messages:2.0:ListResponse"],
        "totalResults": total,
        "startIndex": startIndex,
        "itemsPerPage": len(rows),
        "Resources": [_scim_user(u) for u in rows],
    }


@router.get("/Users/{user_id}")
def get_user(user_id: str, org: Organization = Depends(get_scim_organization), db: Session = Depends(get_db)):
    return _scim_user(_get_org_user(db, org, user_id))


@router.post("/Users", status_code=201)
def create_user(
    payload: ScimUserWrite,
    org: Organization = Depends(get_scim_organization),
    db: Session = Depends(get_db),
):
    email = payload.userName
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        if existing.organization_id and existing.organization_id != org.id:
            raise AppError("CONFLICT", "This email already belongs to a different organization.", 409)
        existing.organization_id = org.id
        existing.plan = "enterprise"
        existing.is_active = payload.active
        if payload.name:
            existing.first_name = payload.name.givenName or existing.first_name
            existing.last_name = payload.name.familyName or existing.last_name
        db.commit()
        db.refresh(existing)
        return _scim_user(existing)

    user = User(
        email=email,
        first_name=payload.name.givenName if payload.name else None,
        last_name=payload.name.familyName if payload.name else None,
        hashed_password=None,
        organization_id=org.id,
        plan="enterprise",
        is_active=payload.active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _scim_user(user)


@router.put("/Users/{user_id}")
def replace_user(
    user_id: str,
    payload: ScimUserWrite,
    org: Organization = Depends(get_scim_organization),
    db: Session = Depends(get_db),
):
    user = _get_org_user(db, org, user_id)
    user.email = payload.userName
    user.is_active = payload.active
    if payload.name:
        user.first_name = payload.name.givenName
        user.last_name = payload.name.familyName
    db.commit()
    db.refresh(user)
    return _scim_user(user)


@router.patch("/Users/{user_id}")
def patch_user(
    user_id: str,
    payload: ScimPatchRequest,
    org: Organization = Depends(get_scim_organization),
    db: Session = Depends(get_db),
):
    user = _get_org_user(db, org, user_id)
    for op in payload.Operations:
        path = (op.path or "").strip().lower()
        # Okta/Azure AD overwhelmingly deprovision via PATCH {"path": "active", "value": false};
        # some older connectors instead send a bare object with no `path`.
        if path == "active":
            user.is_active = bool(op.value)
        elif path == "" and isinstance(op.value, dict) and "active" in op.value:
            user.is_active = bool(op.value["active"])
        elif path == "name.givenname":
            user.first_name = op.value
        elif path == "name.familyname":
            user.last_name = op.value
    db.commit()
    db.refresh(user)
    return _scim_user(user)


@router.delete("/Users/{user_id}", status_code=204)
def delete_user(user_id: str, org: Organization = Depends(get_scim_organization), db: Session = Depends(get_db)):
    # A soft deactivation, not `db.delete(user)` — hard-deleting would cascade
    # and destroy the user's scan history/audit trail, which is the opposite
    # of what an offboarding IT admin actually wants from "deprovision this user".
    user = _get_org_user(db, org, user_id)
    user.is_active = False
    db.commit()
    return None
