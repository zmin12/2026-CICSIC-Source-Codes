"""读取当前 Windows 用户的通用凭据，避免把密码写进 .env。"""

import sys


def read_secret(target: str) -> str:
    if sys.platform != "win32":
        raise RuntimeError("系统凭据读取当前只支持 Windows")
    try:
        import win32cred

        credential = win32cred.CredRead(
            target,
            win32cred.CRED_TYPE_GENERIC,
        )
    except Exception as exc:
        raise RuntimeError(f"Windows 凭据不存在或不可读：{target}") from exc

    blob = credential["CredentialBlob"]
    if isinstance(blob, str):
        return blob
    if b"\x00" in blob:
        return blob.decode("utf-16-le")
    try:
        return blob.decode("utf-8")
    except UnicodeDecodeError:
        return blob.decode("utf-16-le")


def write_secret(target: str, username: str, secret: str) -> None:
    if sys.platform != "win32":
        raise RuntimeError("系统凭据写入当前只支持 Windows")
    import win32cred

    win32cred.CredWrite(
        {
            "Type": win32cred.CRED_TYPE_GENERIC,
            "TargetName": target,
            "UserName": username,
            "CredentialBlob": secret,
            "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
        },
        0,
    )
