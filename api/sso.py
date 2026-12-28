from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import requests as http_requests
from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse
from jose import jwt as jose_jwt, JWTError
from sqlalchemy.orm import Session

from api.auth import _issue_tokens
from config.project_config import API_BASE_URL, WEBAPP_BASE_URL, SECRET_KEY, ALGORITHM
from database import get_db
from models.organization import Organization
from models.sso_config import SsoConfig
from models.user import User
from schemas.sso import SsoStartRequest
from utils.errors import AppError

router = APIRouter()

# Must exactly match the redirect URI registered in the customer's IdP app —
# OIDC providers reject a mismatch, so this can't be derived differently
# per-request (e.g. from the request host) without breaking that match.
REDIRECT_URI = f"{API_BASE_URL}/auth/sso/callback"
STATE_EXPIRE_MINUTES = 10


def domain_of(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower()


def _discover_oidc(issuer: str) -> dict:
    resp = http_requests.get(f"{issuer.rstrip('/')}/.well-known/openid-configuration", timeout=5)
    resp.raise_for_status()
    return resp.json()


def _ensure_discovery(config: SsoConfig, db: Session) -> None:
    """Cache the IdP's discovery doc on the SsoConfig row the first time it's
    needed, so every login after that doesn't re-fetch it."""
    if config.authorization_endpoint and config.token_endpoint and config.jwks_uri:
        return
    doc = _discover_oidc(config.issuer)
    config.authorization_endpoint = doc["authorization_endpoint"]
    config.token_endpoint = doc["token_endpoint"]
    config.jwks_uri = doc["jwks_uri"]
    db.commit()


def _make_state(organization_id: int, client: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=STATE_EXPIRE_MINUTES)
    return jose_jwt.encode(
        {"org_id": organization_id, "client": client, "exp": expire, "type": "sso_state"},
        SECRET_KEY, algorithm=ALGORITHM,
    )


def _read_state(state: str) -> tuple[int, str]:
    try:
        payload = jose_jwt.decode(state, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise AppError("UNAUTHORIZED", "Invalid or expired SSO state.", 401)
    if payload.get("type") != "sso_state":
        raise AppError("UNAUTHORIZED", "Invalid SSO state.", 401)
    # Older states (issued before "client" existed) default to mobile.
    return payload["org_id"], payload.get("client", "mobile")


def _active_sso_org_for_domain(db: Session, domain: str) -> Organization | None:
    org = (
        db.query(Organization)
        .filter(Organization.domain == domain, Organization.sso_enabled == True)  # noqa: E712
        .first()
    )
    if not org or not org.sso_config or not org.sso_config.is_active:
        return None
    return org


@router.post("/start")
def start_sso(payload: SsoStartRequest, db: Session = Depends(get_db)):
    domain = domain_of(payload.email)
    org = _active_sso_org_for_domain(db, domain)
    if not org:
        raise AppError("SSO_NOT_CONFIGURED", "Single sign-on isn't set up for this email domain.", 404)

    config = org.sso_config
    try:
        _ensure_discovery(config, db)
    except Exception as e:
        raise AppError("SSO_CONFIG_ERROR", f"Could not reach the identity provider: {e}", 502)

    state = _make_state(org.id, payload.client)
    params = {
        "response_type": "code",
        "client_id": config.client_id,
        "redirect_uri": REDIRECT_URI,
        "scope": "openid email profile",
        "state": state,
    }
    return {"authorizationUrl": f"{config.authorization_endpoint}?{urlencode(params)}"}


def _app_redirect_uri(client: str) -> str:
    """Where the browser goes after the code exchange finishes — NOT the
    same as REDIRECT_URI above, which is the fixed IdP-facing callback."""
    if client == "web":
        return f"{WEBAPP_BASE_URL}/api/auth/sso-callback"
    return "fivedot://sso-callback"


def _error_redirect(code: str, message: str, client: str = "mobile") -> RedirectResponse:
    """
    Every failure below happens while the user is sitting either inside the
    mobile app's in-app browser session (WebBrowser.openAuthSessionAsync) or
    a full-page redirect from the web app — both only resolve once they see
    a redirect back to their own app, so a bare AppError here would strand
    them looking at a raw JSON error page with no way back. Redirect with
    ?error=... instead, same scheme as the success path.
    """
    params = urlencode({"error": code, "error_description": message})
    return RedirectResponse(url=f"{_app_redirect_uri(client)}?{params}")


@router.get("/callback")
def sso_callback(code: str, state: str, db: Session = Depends(get_db)):
    try:
        org_id, client = _read_state(state)
    except AppError as e:
        # client is unknown here (state itself didn't decode) — mobile is
        # the long-standing default, matching this endpoint's behavior
        # before "web" existed at all.
        return _error_redirect(e.code, e.message)

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org or not org.sso_config:
        return _error_redirect("SSO_CONFIG_ERROR", "SSO configuration no longer exists.", client)
    config = org.sso_config

    token_resp = http_requests.post(
        config.token_endpoint,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "client_id": config.client_id,
            "client_secret": config.client_secret,
        },
        timeout=10,
    )
    if token_resp.status_code != 200:
        return _error_redirect("UNAUTHORIZED", "Identity provider rejected the authorization code.", client)

    id_token = token_resp.json().get("id_token")
    if not id_token:
        return _error_redirect("UNAUTHORIZED", "Identity provider did not return an id_token.", client)

    try:
        jwks = http_requests.get(config.jwks_uri, timeout=5).json()
        header = jose_jwt.get_unverified_header(id_token)
        key = next((k for k in jwks["keys"] if k["kid"] == header.get("kid")), None)
        if not key:
            raise ValueError("Matching identity provider public key not found.")
        info = jose_jwt.decode(
            id_token,
            key,
            algorithms=["RS256"],
            audience=config.client_id,
            issuer=config.issuer,
            options={"verify_at_hash": False},
        )
    except Exception as e:
        return _error_redirect("UNAUTHORIZED", f"Invalid identity provider token: {e}", client)

    email = info.get("email")
    if not email:
        return _error_redirect("UNAUTHORIZED", "Identity provider did not include an email.", client)
    if domain_of(email) != org.domain:
        return _error_redirect("UNAUTHORIZED", "This account's email domain doesn't match the organization.", client)

    # JIT provisioning: a successful SSO login is itself the entitlement —
    # the customer already pays for the org's Enterprise seats, so members
    # don't separately purchase anything to get `plan: "enterprise"`.
    user = db.query(User).filter(User.email == email).first()
    if user:
        if user.organization_id and user.organization_id != org.id:
            return _error_redirect("CONFLICT", "This email already belongs to a different organization.", client)
        user.organization_id = org.id
        user.plan = "enterprise"
    else:
        user = User(
            email=email,
            name=info.get("name"),
            hashed_password=None,
            organization_id=org.id,
            plan="enterprise",
        )
        db.add(user)
    db.commit()
    db.refresh(user)

    if not user.is_active:
        return _error_redirect("ACCOUNT_DEACTIVATED", "This account has been deactivated.", client)

    tokens = _issue_tokens(user, db)
    redirect_params = urlencode({
        "access_token": tokens["accessToken"],
        "refresh_token": tokens["refreshToken"],
    })
    return RedirectResponse(url=f"{_app_redirect_uri(client)}?{redirect_params}")
