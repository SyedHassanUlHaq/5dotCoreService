from typing import Literal

from pydantic import BaseModel, EmailStr


class SsoStartRequest(BaseModel):
    email: EmailStr
    # Which app initiated the flow, so /callback knows where to send the
    # browser back to once the code exchange finishes — the OIDC
    # redirect_uri registered with the customer's IdP must stay fixed
    # (always this backend's own /callback), so this can't be derived from
    # that. Defaults to "mobile" so the existing app's calls (which don't
    # send this field) keep working unchanged.
    client: Literal["mobile", "web"] = "mobile"
