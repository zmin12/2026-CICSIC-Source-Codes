"""Backward-compatible JWT imports. New code should use utils.jwt_handler."""

from utils.jwt_handler import create_access_token, verify_token


def create_token(user_id: int):
    # Preserve the old call shape without inventing elder/family privileges.
    return create_access_token({"sub": str(user_id), "role": "legacy"})


def decode_token(token: str):
    payload = verify_token(token)
    if not payload:
        return None
    return {"user_id": payload["id"], "role": payload["role"]}


__all__ = [
    "create_access_token",
    "verify_token",
    "create_token",
    "decode_token",
]
