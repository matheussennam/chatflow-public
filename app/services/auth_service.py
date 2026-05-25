from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.models import PlanTier, User


class AuthService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.settings = get_settings()

    def hash_password(self, password: str) -> str:
        return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    def verify_password(self, password: str, hashed: str) -> bool:
        return bcrypt.checkpw(password.encode(), hashed.encode())

    def create_token(self, user: User) -> str:
        payload = {
            "sub": str(user.id),
            "company_id": user.company_id,
            "exp": datetime.now(UTC) + timedelta(minutes=self.settings.jwt_expire_minutes),
        }
        return jwt.encode(payload, self.settings.jwt_secret_key, algorithm=self.settings.jwt_algorithm)

    def decode_token(self, token: str) -> dict:
        return jwt.decode(token, self.settings.jwt_secret_key, algorithms=[self.settings.jwt_algorithm])

    def get_user_by_email(self, email: str) -> User | None:
        return self.session.query(User).filter(User.email == email).first()

    def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.session.query(User).filter(User.id == user_id).first()

    def register(self, *, name: str, email: str, password: str, plan: str = "starter") -> User:
        company_id = uuid.uuid4().hex[:12]
        user = User(
            email=email.lower().strip(),
            password_hash=self.hash_password(password),
            name=name.strip(),
            company_id=company_id,
            plan=PlanTier(plan),
            is_active=True,
            trial_ends_at=datetime.now(UTC) + timedelta(days=7),
        )
        self.session.add(user)
        self.session.flush()
        return user

    def login(self, *, email: str, password: str) -> tuple[User, str]:
        user = self.get_user_by_email(email.lower().strip())
        if not user or not self.verify_password(password, user.password_hash):
            raise ValueError("Invalid credentials")
        if not user.is_active:
            raise ValueError("Account is deactivated")
        token = self.create_token(user)
        return user, token
