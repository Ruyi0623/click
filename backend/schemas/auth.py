import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
_EMAIL_RE = re.compile(EMAIL_PATTERN)


def _normalize_email(cls, value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip().lower()
    if not _EMAIL_RE.match(value):
        raise ValueError("邮箱格式不正确")
    return value


class SendCodeRequest(BaseModel):
    phone: str = Field(..., min_length=11, max_length=20, examples=["13800138000"])
    # 仅作一致性校验：验证码只会发到账号已绑定的邮箱，
    # 若填写了与绑定邮箱不一致的地址，服务端会拒绝发送。
    email: Optional[str] = Field(None, examples=["user@example.com"])

    _check_email = field_validator("email", mode="after")(_normalize_email)


class LoginRequest(BaseModel):
    phone: str = Field(..., min_length=11, max_length=20)
    code: str = Field(..., min_length=6, max_length=6)
    nickname: Optional[str] = Field(None, min_length=1, max_length=50)


class WxLoginRequest(BaseModel):
    code: str = Field(..., min_length=1, examples=["0a3lGd000xxx"])


class PasswordLoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)


class BindUsernameRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)
    nickname: Optional[str] = Field(None, min_length=1, max_length=50)
    birthday: Optional[str] = Field(None, examples=["2000-01-15"])


class BindEmailCodeRequest(BaseModel):
    email: str = Field(..., examples=["user@example.com"])

    _check_email = field_validator("email", mode="after")(_normalize_email)


class BindEmailRequest(BaseModel):
    email: str = Field(..., examples=["user@example.com"])
    # 必须先调用 POST /auth/bind-email/send-code 向该邮箱发码，再带码绑定。
    code: str = Field(..., min_length=6, max_length=6)

    _check_email = field_validator("email", mode="after")(_normalize_email)


class UpdateProfileRequest(BaseModel):
    nickname: Optional[str] = Field(None, min_length=1, max_length=50)
    birthday: Optional[str] = Field(None, examples=["2000-01-15"])
    gender: Optional[str] = Field(None, pattern="^(male|female)$")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    nickname: str


class UserProfile(BaseModel):
    id: str
    phone: Optional[str] = None
    nickname: str
    avatar_url: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    birthday: Optional[str] = None
    gender: Optional[str] = None
    has_couple: bool
    has_password: bool = False
