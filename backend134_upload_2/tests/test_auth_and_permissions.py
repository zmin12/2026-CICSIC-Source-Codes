import pytest

from core.config import settings


def test_non_test_environment_rejects_weak_jwt_secret(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "jwt_secret_key", "dev-only-change-me")
    with pytest.raises(RuntimeError):
        settings.validate_security()

    monkeypatch.setattr(settings, "jwt_secret_key", "x" * 32)
    monkeypatch.setattr(settings, "database_url", "sqlite:///configured.db")
    monkeypatch.setattr(settings, "ocr_require_encryption", False)
    settings.validate_security()


def test_registration_login_and_authentication(client, auth_factory):
    headers = auth_factory("elder001", "elder")
    assert client.get("/user/me", headers=headers).json()["role"] == "elder"
    assert client.get("/user/me").status_code == 401

    duplicate = client.post(
        "/user/register",
        json={"username": "elder001", "password": "Password123", "role": "elder"},
    )
    assert duplicate.status_code == 409

    invalid_role = client.post(
        "/user/register",
        json={"username": "admin001", "password": "Password123", "role": "admin"},
    )
    assert invalid_role.status_code == 422

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database"] == "ok"


def test_change_password_invalidates_old_password(client, auth_factory):
    headers = auth_factory("password_user", "elder")
    wrong = client.put(
        "/user/password",
        headers=headers,
        json={
            "current_password": "wrong-password",
            "new_password": "NewPassword456",
        },
    )
    assert wrong.status_code == 400

    changed = client.put(
        "/user/password",
        headers=headers,
        json={
            "current_password": "Password123",
            "new_password": "NewPassword456",
        },
    )
    assert changed.status_code == 200
    assert client.get("/user/me", headers=headers).status_code == 401
    assert (
        client.post(
            "/user/login",
            json={"username": "password_user", "password": "Password123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/user/login",
            json={"username": "password_user", "password": "NewPassword456"},
        ).status_code
        == 200
    )


def test_family_can_manage_only_bound_elder(client, auth_factory):
    elder_headers = auth_factory("elder002", "elder")
    family_headers = auth_factory("family002", "family")
    outsider_headers = auth_factory("family003", "family")

    elder_id = client.get("/user/me", headers=elder_headers).json()["id"]
    family_id = client.get("/user/me", headers=family_headers).json()["id"]

    bind = client.post(
        "/relationship/",
        headers=elder_headers,
        json={"family_id": family_id, "relation": "daughter"},
    )
    assert bind.status_code == 200, bind.text

    plan = client.post(
        "/medicine/",
        headers=family_headers,
        json={
            "elder_id": elder_id,
            "medicine_name": "阿司匹林",
            "time": "08:00:00",
        },
    )
    assert plan.status_code == 200, plan.text

    denied = client.get(
        f"/medicine/?elder_id={elder_id}", headers=outsider_headers
    )
    assert denied.status_code == 403

    visible = client.get(
        f"/medicine/?elder_id={elder_id}", headers=family_headers
    )
    assert visible.status_code == 200
    assert visible.json()["data"][0]["medicine_name"] == "阿司匹林"
