from pydantic import BaseModel, Field, field_validator
from app.users.roles import validate_role


class UserCreate(BaseModel):
    username: str
    full_name: str
    role: str
    password: str

    @field_validator("role")
    @classmethod
    def validate_user_role(cls, value: str) -> str:
        return validate_role(value)


class UserResponse(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    is_active: bool

class UserLogin(BaseModel):
    username: str
    password: str


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    role: str | None = None
    is_active: bool | None = None

    @field_validator("role")
    @classmethod
    def validate_optional_role(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return validate_role(value)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)
