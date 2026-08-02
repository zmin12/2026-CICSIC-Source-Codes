from models.medicine import Medicine, MedicinePlan
from models.profile import UserProfile
from models.relationship import Relationship
from models.task import MedicineTask
from models.user import User


def test_account_deletion_anonymizes_and_revokes_access(
    client,
    auth_factory,
    db,
):
    elder_headers = auth_factory("delete_elder", "elder")
    family_headers = auth_factory("delete_family", "family")
    elder = db.query(User).filter(User.username == "delete_elder").one()
    family = db.query(User).filter(User.username == "delete_family").one()
    elder_id = elder.id

    assert (
        client.post(
            "/profile/",
            headers=elder_headers,
            json={
                "real_name": "待删除姓名",
                "phone": "13800000000",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/relationship/",
            headers=elder_headers,
            json={"family_id": family.id},
        ).status_code
        == 200
    )
    drug = client.post(
        "/drug/add",
        headers=elder_headers,
        json={"name": "注销测试药品"},
    )
    assert drug.status_code == 200
    plan = client.post(
        "/medicine/",
        headers=elder_headers,
        json={"medicine_name": "注销测试药品", "time": "23:59:00"},
    )
    assert plan.status_code == 200

    wrong = client.request(
        "DELETE",
        "/user/me",
        headers=elder_headers,
        json={
            "current_password": "wrong-password",
            "confirmation": "注销账号",
        },
    )
    assert wrong.status_code == 400

    deleted = client.request(
        "DELETE",
        "/user/me",
        headers=elder_headers,
        json={
            "current_password": "Password123",
            "confirmation": "注销账号",
        },
    )
    assert deleted.status_code == 200
    assert client.get("/user/me", headers=elder_headers).status_code == 401
    assert (
        client.post(
            "/user/login",
            json={"username": "delete_elder", "password": "Password123"},
        ).status_code
        == 401
    )

    db.expire_all()
    deleted_user = db.get(User, elder_id)
    assert deleted_user.is_deleted is True
    assert deleted_user.username.startswith(f"deleted_{elder_id}_")
    assert db.query(UserProfile).filter_by(user_id=elder_id).first() is None
    assert (
        db.query(Relationship)
        .filter(Relationship.elder_id == elder_id)
        .first()
        is None
    )
    assert (
        db.query(MedicinePlan)
        .filter_by(user_id=elder_id, enabled=True)
        .first()
        is None
    )
    assert (
        db.query(Medicine)
        .filter_by(created_by=elder_id, is_active=True)
        .first()
        is None
    )
    assert (
        db.query(MedicineTask)
        .filter(
            MedicineTask.user_id == elder_id,
            MedicineTask.status.in_(["waiting", "reminding"]),
        )
        .first()
        is None
    )

    reused = client.post(
        "/user/register",
        json={
            "username": "delete_elder",
            "password": "Password456",
            "role": "elder",
        },
    )
    assert reused.status_code == 201


def test_household_owner_must_transfer_or_dissolve_before_deletion(
    client,
    auth_factory,
):
    headers = auth_factory("delete_owner", "elder")
    created = client.post(
        "/family/",
        headers=headers,
        json={"name": "不能遗留所有者的家庭"},
    )
    assert created.status_code == 200

    response = client.request(
        "DELETE",
        "/user/me",
        headers=headers,
        json={
            "current_password": "Password123",
            "confirmation": "注销账号",
        },
    )
    assert response.status_code == 409
    assert "转让或解散" in response.json()["detail"]


def test_drug_update_delete_and_ownership(client, auth_factory, db):
    owner_headers = auth_factory("drug_owner", "elder")
    outsider_headers = auth_factory("drug_outsider", "family")

    created = client.post(
        "/drug/add",
        headers=owner_headers,
        json={"name": "原药名", "description": "原说明"},
    )
    assert created.status_code == 200
    medicine_id = created.json()["data"]["id"]
    assert created.json()["data"]["editable"] is True

    duplicate = client.post(
        "/drug/add",
        headers=owner_headers,
        json={"name": "原药名"},
    )
    assert duplicate.status_code == 409

    denied = client.put(
        f"/drug/{medicine_id}",
        headers=outsider_headers,
        json={"name": "越权修改"},
    )
    assert denied.status_code == 403

    updated = client.put(
        f"/drug/{medicine_id}",
        headers=owner_headers,
        json={"name": "新药名", "description": "新说明"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "新药名"

    denied_delete = client.delete(
        f"/drug/{medicine_id}",
        headers=outsider_headers,
    )
    assert denied_delete.status_code == 403

    deleted = client.delete(
        f"/drug/{medicine_id}",
        headers=owner_headers,
    )
    assert deleted.status_code == 200
    assert client.get("/drug/list", headers=owner_headers).json()["data"] == []
    db.expire_all()
    assert db.get(Medicine, medicine_id).is_active is False
