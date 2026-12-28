from pydantic import BaseModel, EmailStr


class SsoStartRequest(BaseModel):
    email: EmailStr
