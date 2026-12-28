from typing import Any
from pydantic import BaseModel


class ScimName(BaseModel):
    givenName: str | None = None
    familyName: str | None = None


class ScimEmail(BaseModel):
    value: str
    type: str | None = None
    primary: bool | None = None


class ScimUserWrite(BaseModel):
    schemas: list[str] = ["urn:ietf:params:scim:schemas:core:2.0:User"]
    userName: str
    name: ScimName | None = None
    emails: list[ScimEmail] | None = None
    active: bool = True


class ScimPatchOperation(BaseModel):
    op: str
    path: str | None = None
    value: Any = None


class ScimPatchRequest(BaseModel):
    schemas: list[str] = []
    Operations: list[ScimPatchOperation]
