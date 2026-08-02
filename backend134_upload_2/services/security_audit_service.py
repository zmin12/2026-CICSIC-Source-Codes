import json

from sqlalchemy import or_

from models.security import SecurityAuditLog


class SecurityAuditService:
    @staticmethod
    def record(
        db,
        *,
        event: str,
        outcome: str,
        actor_user_id: int | None = None,
        target_user_id: int | None = None,
        ip_address: str | None = None,
        detail: dict | str | None = None,
    ) -> SecurityAuditLog:
        if isinstance(detail, dict):
            detail = json.dumps(detail, ensure_ascii=False, sort_keys=True)
        if detail:
            detail = detail[:500]
        row = SecurityAuditLog(
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            event=event,
            outcome=outcome,
            ip_address=ip_address,
            detail=detail,
        )
        db.add(row)
        return row

    @staticmethod
    def list_for_user(db, user_id: int, limit: int = 50):
        return (
            db.query(SecurityAuditLog)
            .filter(
                or_(
                    SecurityAuditLog.actor_user_id == user_id,
                    SecurityAuditLog.target_user_id == user_id,
                )
            )
            .order_by(SecurityAuditLog.created_at.desc(), SecurityAuditLog.id.desc())
            .limit(limit)
            .all()
        )

    @staticmethod
    def serialize(row: SecurityAuditLog) -> dict:
        return {
            "id": row.id,
            "actor_user_id": row.actor_user_id,
            "target_user_id": row.target_user_id,
            "event": row.event,
            "outcome": row.outcome,
            "ip_address": row.ip_address,
            "detail": row.detail,
            "created_at": row.created_at.isoformat(),
        }
