"""轮换 MySQL 项目账户，并把密码保存到 Windows 凭据管理器。"""

import argparse
import getpass
import secrets

from dotenv import dotenv_values

from core.credential_store import write_secret
from scripts.configure_mysql import (
    APP_USER,
    ENV_PATH,
    MIGRATOR_USER,
    configure_accounts,
    run_migrations,
    verify_app_account,
)


DATABASE = "medicine_backend"
APP_TARGET = "medicine-backend/mysql/medicine-app"
MIGRATOR_TARGET = "medicine-backend/mysql/medicine-migrator"


def read_root_password(use_gui: bool) -> str:
    if not use_gui:
        return getpass.getpass("请输入 MySQL root 密码: ")

    import tkinter as tk
    from tkinter import simpledialog

    root = tk.Tk()
    root.withdraw()
    password = simpledialog.askstring(
        "恢复 MySQL 连接",
        "请输入 MySQL root 密码：",
        show="●",
        parent=root,
    )
    root.destroy()
    if password is None:
        raise RuntimeError("用户取消了密码输入")
    return password


def mysql_url(username: str) -> str:
    return (
        f"mysql+pymysql://{username}@127.0.0.1:3306/"
        f"{DATABASE}?charset=utf8mb4"
    )


def write_sanitized_env(values: dict[str, str]) -> None:
    updated = dict(values)
    updated.update(
        {
            "DATABASE_URL": mysql_url(APP_USER),
            "MIGRATION_DATABASE_URL": mysql_url(MIGRATOR_USER),
            "DATABASE_PASSWORD_CREDENTIAL": APP_TARGET,
            "MIGRATION_DATABASE_PASSWORD_CREDENTIAL": MIGRATOR_TARGET,
            "AUTO_CREATE_TABLES": "false",
        }
    )
    content = "\n".join(
        f"{key}={value}" for key, value in updated.items()
    ) + "\n"
    temporary = ENV_PATH.with_suffix(".env.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(ENV_PATH)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gui-password", action="store_true")
    args = parser.parse_args()

    root_password = read_root_password(args.gui_password)
    app_password = secrets.token_urlsafe(32)
    migrator_password = secrets.token_urlsafe(32)
    configure_accounts(
        root_password,
        app_password,
        migrator_password,
        DATABASE,
    )
    write_secret(APP_TARGET, APP_USER, app_password)
    write_secret(MIGRATOR_TARGET, MIGRATOR_USER, migrator_password)

    values = {
        key: value
        for key, value in dotenv_values(ENV_PATH).items()
        if value is not None
    }
    write_sanitized_env(values)
    run_migrations(
        {
            **values,
            "DATABASE_URL": (
                "mysql+pymysql://medicine_app:"
                f"{app_password}@127.0.0.1:3306/{DATABASE}?charset=utf8mb4"
            ),
            "MIGRATION_DATABASE_URL": (
                "mysql+pymysql://medicine_migrator:"
                f"{migrator_password}@127.0.0.1:3306/"
                f"{DATABASE}?charset=utf8mb4"
            ),
        }
    )
    version, table_count = verify_app_account(app_password, DATABASE)
    print(
        f"SUCCESS database={DATABASE} MySQL={version} tables={table_count}"
    )
    print("数据库密码仅保存在当前 Windows 用户的凭据管理器中。")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FAILED {type(exc).__name__}: {exc}")
        raise
