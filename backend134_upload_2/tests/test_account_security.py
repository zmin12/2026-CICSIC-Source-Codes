from datetime import timedelta

from core.clock import local_now
from core.config import settings
from models.user import User


def test_failed_logins_temporarily_lock_account(
    client,
    db,
    monkeypatch,
):
    monkeypatch.setattr(settings, "account_lock_attempts", 3)
    registered = client.post(
        "/user/register",
        json={
            "username": "locked_user",
            "password": "Password123",
            "role": "elder",
        },
    )
    assert registered.status_code == 201

    for expected_status in (401, 401, 423):
        response = client.post(
            "/user/login",
            json={"username": "locked_user", "password": "wrong-password"},
        )
        assert response.status_code == expected_status

    blocked = client.post(
        "/user/login",
        json={"username": "locked_user", "password": "Password123"},
    )
    assert blocked.status_code == 423

    user = db.query(User).filter(User.username == "locked_user").first()
    user.locked_until = local_now() - timedelta(seconds=1)
    db.commit()

    recovered = client.post(
        "/user/login",
        json={"username": "locked_user", "password": "Password123"},
    )
    assert recovered.status_code == 200


def test_login_rate_limit_returns_429(client, monkeypatch):
    client.post(
        "/user/register",
        json={
            "username": "rate_limited_user",
            "password": "Password123",
            "role": "elder",
        },
    )
    monkeypatch.setattr(
        "services.user_service.LoginProtectionService.is_rate_limited",
        lambda *_args, **_kwargs: True,
    )
    response = client.post(
        "/user/login",
        json={
            "username": "rate_limited_user",
            "password": "Password123",
        },
    )
    assert response.status_code == 429


def test_freeze_reset_unfreezes_and_audits_account(client, auth_factory):
    headers = auth_factory("frozen_user", "elder")
    frozen = client.post(
        "/user/freeze",
        headers=headers,
        json={
            "current_password": "Password123",
            "reason": "发现异常登录",
        },
    )
    assert frozen.status_code == 200
    assert client.get("/user/me", headers=headers).status_code == 401
    assert (
        client.post(
            "/user/login",
            json={"username": "frozen_user", "password": "Password123"},
        ).status_code
        == 423
    )

    requested = client.post(
        "/user/password/forgot",
        json={"username": "frozen_user"},
    )
    assert requested.status_code == 200
    token = requested.json()["data"]["reset_token"]

    reset = client.post(
        "/user/password/reset",
        json={"token": token, "new_password": "NewPassword456"},
    )
    assert reset.status_code == 200
    assert (
        client.post(
            "/user/login",
            json={"username": "frozen_user", "password": "Password123"},
        ).status_code
        == 401
    )
    login = client.post(
        "/user/login",
        json={"username": "frozen_user", "password": "NewPassword456"},
    )
    assert login.status_code == 200
    new_headers = {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }

    audit = client.get("/user/security-audit", headers=new_headers)
    assert audit.status_code == 200
    events = {row["event"] for row in audit.json()["data"]}
    assert {
        "account_frozen",
        "password_reset_requested",
        "password_reset_completed",
    }.issubset(events)


def test_forgot_password_does_not_reveal_unknown_account(client):
    response = client.post(
        "/user/password/forgot",
        json={"username": "account_does_not_exist"},
    )
    assert response.status_code == 200
    assert response.json()["data"] is None
