from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_db
from app.core.errors import ConflictError, ForbiddenError
from app.core.security import AuthRateLimiter
from app.domain.models import User
from app.services.auth_service import AuthService

_auth_limiter = AuthRateLimiter()


router = APIRouter(
    prefix="/auth",
    tags=["auth"],
)


# ── Schemas ──


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    plan: str = "starter"

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
        if not re.match(pattern, v):
            raise ValueError("Invalid email format")
        return v.lower().strip()

    @field_validator("password")
    @classmethod
    def password_complexity(cls, v: str) -> str:
        if not any(c.isalpha() for c in v):
            raise ValueError("Password must contain at least one letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class LoginRequest(BaseModel):
    email: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=200)


class UserResponse(BaseModel):
    id: str
    email: str
    name: str
    company_id: str
    plan: str
    trial_ends_at: str | None
    created_at: str

    @classmethod
    def from_user(cls, user: User) -> UserResponse:
        return cls(
            id=str(user.id),
            email=user.email,
            name=user.name,
            company_id=user.company_id,
            plan=user.plan.value,
            trial_ends_at=user.trial_ends_at.isoformat() if user.trial_ends_at else None,
            created_at=user.created_at.isoformat(),
        )


class AuthResponse(BaseModel):
    token: str
    user: UserResponse


# ── Endpoints ──


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    if not _auth_limiter.allow(client_ip):
        from app.core.errors import AppError

        raise AppError(message="Too many attempts. Try again later.", code="rate_limited", status_code=429)
    service = AuthService(db)
    if service.get_user_by_email(payload.email):
        raise ConflictError(message="Email já cadastrado", code="email_exists")
    user = service.register(
        name=payload.name,
        email=payload.email,
        password=payload.password,
        plan=payload.plan,
    )
    db.commit()
    token = service.create_token(user)
    return AuthResponse(token=token, user=UserResponse.from_user(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    if not _auth_limiter.allow(client_ip):
        from app.core.errors import AppError

        raise AppError(message="Too many attempts. Try again later.", code="rate_limited", status_code=429)
    service = AuthService(db)
    try:
        user, token = service.login(email=payload.email, password=payload.password)
    except ValueError as exc:
        raise ForbiddenError(message="Email ou senha incorretos", code="invalid_credentials") from exc
    return AuthResponse(token=token, user=UserResponse.from_user(user))


@router.get("/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)):
    return UserResponse.from_user(user)


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.name is not None:
        user.name = payload.name.strip()
    db.commit()
    db.refresh(user)
    return UserResponse.from_user(user)


@router.post("/me/change-password")
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = AuthService(db)
    if not service.verify_password(payload.current_password, user.password_hash):
        raise ForbiddenError(message="Senha atual incorreta", code="wrong_password")
    user.password_hash = service.hash_password(payload.new_password)
    db.commit()
    return {"status": "ok"}
