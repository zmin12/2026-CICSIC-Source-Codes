import os

os.environ["DATABASE_URL"] = "sqlite:///./.test_medicine.db"
os.environ["MIGRATION_DATABASE_URL"] = "sqlite:///./.test_medicine.db"
os.environ["DATABASE_PASSWORD_CREDENTIAL"] = ""
os.environ["MIGRATION_DATABASE_PASSWORD_CREDENTIAL"] = ""
os.environ["APP_ENV"] = "test"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["AUTO_CREATE_TABLES"] = "false"
os.environ["JWT_SECRET_KEY"] = "test-secret"
os.environ["PASSWORD_RESET_EXPOSE_TOKEN"] = "true"

import pytest
from fastapi.testclient import TestClient

import models  # noqa: F401
from core.deps import get_db
from database import Base, SessionLocal, engine
from main import app


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    def override_get_db():
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register_and_login(client, username, role):
    response = client.post(
        "/user/register",
        json={"username": username, "password": "Password123", "role": role},
    )
    assert response.status_code == 201, response.text
    response = client.post(
        "/user/login",
        json={"username": username, "password": "Password123"},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"], response


@pytest.fixture
def auth_factory(client):
    def factory(username, role):
        token, _ = register_and_login(client, username, role)
        return {"Authorization": f"Bearer {token}"}

    return factory
