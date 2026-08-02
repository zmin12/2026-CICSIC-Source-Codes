import argparse
import getpass
import os
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote_plus

import pymysql
from cryptography.fernet import Fernet
from dotenv import dotenv_values
from sqlalchemy.engine import make_url


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = PROJECT_ROOT / ".env"
HOST = "127.0.0.1"
PORT = 3306
DATABASE = "medicine"
APP_USER = "medicine_app"
MIGRATOR_USER = "medicine_migrator"


def configure_accounts(
    root_password: str,
    app_password: str | None = None,
    migrator_password: str | None = None,
    database: str = DATABASE,
):
    app_password = app_password or secrets.token_urlsafe(32)
    migrator_password = migrator_password or secrets.token_urlsafe(32)
    connection = pymysql.connect(
        host=HOST,
        port=PORT,
        user="root",
        password=root_password,
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
            )
            for username, password in (
                (APP_USER, app_password),
                (MIGRATOR_USER, migrator_password),
            ):
                cursor.execute(
                    f"CREATE USER IF NOT EXISTS '{username}'@'localhost' "
                    "IDENTIFIED BY %s",
                    (password,),
                )
                cursor.execute(
                    f"ALTER USER '{username}'@'localhost' IDENTIFIED BY %s",
                    (password,),
                )
            cursor.execute(
                "GRANT SELECT, INSERT, UPDATE, DELETE "
                f"ON `{database}`.* TO 'medicine_app'@'localhost'"
            )
            cursor.execute(
                "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, "
                f"INDEX, REFERENCES ON `{database}`.* "
                "TO 'medicine_migrator'@'localhost'"
            )
    finally:
        connection.close()
    return app_password, migrator_password


def revoke_database_access(root_password: str, database: str) -> None:
    connection = pymysql.connect(
        host=HOST,
        port=PORT,
        user="root",
        password=root_password,
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "REVOKE SELECT, INSERT, UPDATE, DELETE "
                f"ON `{database}`.* FROM 'medicine_app'@'localhost'"
            )
            cursor.execute(
                "REVOKE SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, "
                f"INDEX, REFERENCES ON `{database}`.* "
                "FROM 'medicine_migrator'@'localhost'"
            )
    finally:
        connection.close()


def mysql_url(
    username: str,
    password: str,
    database: str = DATABASE,
) -> str:
    return (
        f"mysql+pymysql://{quote_plus(username)}:{quote_plus(password)}"
        f"@{HOST}:{PORT}/{database}?charset=utf8mb4"
    )


def write_env(app_password: str, migrator_password: str):
    if ENV_PATH.exists():
        raise RuntimeError(
            f"{ENV_PATH} 已存在；为避免覆盖密钥，脚本拒绝继续"
        )
    values = {
        "APP_ENV": "development",
        "DATABASE_URL": mysql_url(APP_USER, app_password),
        "MIGRATION_DATABASE_URL": mysql_url(
            MIGRATOR_USER,
            migrator_password,
        ),
        "JWT_SECRET_KEY": secrets.token_urlsafe(48),
        "ACCESS_TOKEN_MINUTES": "60",
        "REDIS_URL": "redis://127.0.0.1:6379/0",
        "REDIS_TIMEOUT_SECONDS": "0.3",
        "MYSQL_POOL_RECYCLE_SECONDS": "1800",
        "TODAY_TASKS_CACHE_SECONDS": "60",
        "REMINDER_LOCK_SECONDS": "300",
        "TASK_SCAN_BATCH_SIZE": "500",
        "APP_TIMEZONE": "Asia/Shanghai",
        "CORS_ORIGINS": "http://localhost:3000,http://localhost:5173",
        "TRUSTED_PROXY_IPS": "",
        "OCR_PROVIDER": "cnocr",
        "OCR_UPLOAD_DIR": "uploads/ocr",
        "OCR_MAX_FILE_BYTES": "10485760",
        "OCR_MAX_PIXELS": "20000000",
        "OCR_REQUIRE_ENCRYPTION": "true",
        "OCR_STORAGE_KEY": Fernet.generate_key().decode("ascii"),
        "OCR_PROCESSING_TIMEOUT_SECONDS": "300",
        "REMINDER_WINDOW_MINUTES": "30",
        "AUTO_CREATE_TABLES": "false",
        "LOGIN_RATE_LIMIT_ATTEMPTS": "10",
        "LOGIN_RATE_LIMIT_WINDOW_SECONDS": "300",
        "ACCOUNT_LOCK_ATTEMPTS": "5",
        "ACCOUNT_LOCK_MINUTES": "15",
        "PASSWORD_RESET_TOKEN_MINUTES": "15",
        "PASSWORD_RESET_REQUEST_COOLDOWN_SECONDS": "60",
        "PASSWORD_RESET_EXPOSE_TOKEN": "false",
        "SCHEDULER_LEASE_KEY": "lease:medicine:scheduler",
        "SCHEDULER_LEASE_SECONDS": "90",
        "SCHEDULER_LEASE_RENEW_SECONDS": "30",
    }
    content = "\n".join(f"{key}={value}" for key, value in values.items()) + "\n"
    ENV_PATH.write_text(content, encoding="utf-8")
    return values


def run_migrations(values: dict):
    environment = os.environ.copy()
    environment.update(values)
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "check"],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
    )


def verify_app_account(app_password: str, database: str = DATABASE):
    connection = pymysql.connect(
        host=HOST,
        port=PORT,
        user=APP_USER,
        password=app_password,
        database=database,
        charset="utf8mb4",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT VERSION()")
            version = cursor.fetchone()[0]
            cursor.execute(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema=%s",
                (database,),
            )
            table_count = cursor.fetchone()[0]
    finally:
        connection.close()
    return version, table_count


def main():
    parser = argparse.ArgumentParser(description="初始化项目 MySQL 数据库与最小权限账户")
    parser.add_argument(
        "--gui-password",
        action="store_true",
        help="使用系统密码对话框输入 MySQL root 密码",
    )
    parser.add_argument(
        "--repair-accounts",
        action="store_true",
        help="按现有 .env 修复数据库账户，不覆盖或轮换密钥",
    )
    args = parser.parse_args()
    if ENV_PATH.exists() and not args.repair_accounts:
        raise RuntimeError(
            f"{ENV_PATH} 已存在；为避免覆盖现有密钥，脚本拒绝继续"
        )
    if not ENV_PATH.exists() and args.repair_accounts:
        raise RuntimeError(f"{ENV_PATH} 不存在，无法修复账户")
    print("将创建 medicine 数据库、最小权限应用账户和迁移账户。")
    print("root 密码仅在本进程内使用，不会写入 .env。")
    if args.gui_password:
        import tkinter as tk
        from tkinter import simpledialog

        root = tk.Tk()
        root.withdraw()
        root_password = simpledialog.askstring(
            "MySQL 初始化",
            "请输入 MySQL root 密码：",
            show="●",
            parent=root,
        )
        root.destroy()
        if root_password is None:
            raise RuntimeError("用户取消了密码输入")
    else:
        root_password = getpass.getpass("请输入 MySQL root 密码: ")
    if args.repair_accounts:
        values = dict(dotenv_values(ENV_PATH))
        app_url = make_url(values["DATABASE_URL"])
        migrator_url = make_url(values["MIGRATION_DATABASE_URL"])
        if (
            app_url.username != APP_USER
            or migrator_url.username != MIGRATOR_USER
            or not app_url.password
            or not migrator_url.password
        ):
            raise RuntimeError(".env 中的 MySQL 账户不符合项目最小权限配置")
        app_password, migrator_password = configure_accounts(
            root_password,
            app_url.password,
            migrator_url.password,
        )
    else:
        app_password, migrator_password = configure_accounts(root_password)
        values = write_env(app_password, migrator_password)
    run_migrations(values)
    version, table_count = verify_app_account(app_password)
    print(f"SUCCESS MySQL={version} tables={table_count}")
    print("应用配置已写入 D:\\medicine_backend\\.env")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FAILED {type(exc).__name__}: {exc}")
        raise
