import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.domain.models import Base, PlanTier
from app.services.auth_service import AuthService


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def auth(db):
    return AuthService(db)


def test_hash_and_verify(auth):
    h = auth.hash_password("mypass123")
    assert h != "mypass123"
    assert auth.verify_password("mypass123", h) is True
    assert auth.verify_password("wrong", h) is False


def test_register_creates_user(auth, db):
    user = auth.register(name="Test", email="test@example.com", password="secret")
    db.commit()
    assert user.email == "test@example.com"
    assert user.plan == PlanTier.STARTER
    assert user.is_active is True
    assert user.company_id


def test_create_and_decode_token(auth, db):
    user = auth.register(name="T", email="t@e.com", password="s")
    db.commit()
    token = auth.create_token(user)
    payload = auth.decode_token(token)
    assert payload["sub"] == str(user.id)
    assert payload["company_id"] == user.company_id
    assert "email" not in payload


def test_get_user_by_email(auth, db):
    auth.register(name="Find", email="find@e.com", password="p")
    db.commit()
    assert auth.get_user_by_email("find@e.com") is not None
    assert auth.get_user_by_email("nope@e.com") is None
