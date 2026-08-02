"""保留旧库，创建迁移可控的新库并切换本地配置。"""

import argparse
import getpass

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

from scripts.configure_mysql import (
    APP_USER,
    ENV_PATH,
    MIGRATOR_USER,
    configure_accounts,
    mysql_url,
    revoke_database_access,
    run_migrations,
    verify_app_account,
)


TARGET_DATABASE = "medicine_backend"


def read_root_password(use_gui: bool) -> str:
    if not use_gui:
        return getpass.getpass("请输入 MySQL root 密码: ")

    import tkinter as tk
    from tkinter import simpledialog

    root = tk.Tk()
    root.withdraw()
    password = simpledialog.askstring(
        "MySQL 数据库迁移",
        "请输入 MySQL root 密码：",
        show="●",
        parent=root,
    )
    root.destroy()
    if password is None:
        raise RuntimeError("用户取消了密码输入")
    return password


def replace_database_urls(values: dict[str, str]) -> dict[str, str]:
    app_url = make_url(values["DATABASE_URL"])
    migrator_url = make_url(values["MIGRATION_DATABASE_URL"])
    if (
        app_url.username != APP_USER
        or migrator_url.username != MIGRATOR_USER
        or not app_url.password
        or not migrator_url.password
    ):
        raise RuntimeError(".env 中的 MySQL 账户不符合项目最小权限配置")

    updated = dict(values)
    updated["DATABASE_URL"] = mysql_url(
        APP_USER,
        app_url.password,
        TARGET_DATABASE,
    )
    updated["MIGRATION_DATABASE_URL"] = mysql_url(
        MIGRATOR_USER,
        migrator_url.password,
        TARGET_DATABASE,
    )
    return updated


def write_env(values: dict[str, str]) -> None:
    content = "\n".join(
        f"{key}={value}" for key, value in values.items()
    ) + "\n"
    temporary = ENV_PATH.with_suffix(".env.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(ENV_PATH)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="保留旧 medicine 库，切换到干净的 medicine_backend 库"
    )
    parser.add_argument("--gui-password", action="store_true")
    parser.add_argument(
        "--switch-only",
        action="store_true",
        help="目标库和授权已存在时，仅验证迁移并切换 .env",
    )
    parser.add_argument(
        "--revoke-legacy-access",
        action="store_true",
        help="成功后撤销应用和迁移账户对旧 medicine 库的授权",
    )
    args = parser.parse_args()
    if args.switch_only and args.revoke_legacy_access:
        parser.error("--switch-only 不能与 --revoke-legacy-access 同时使用")
    if not ENV_PATH.exists():
        raise RuntimeError(".env 不存在，请先运行 MySQL 初始化")

    original_content = ENV_PATH.read_text(encoding="utf-8")
    values = {
        key: value
        for key, value in dotenv_values(ENV_PATH).items()
        if value is not None
    }
    app_url = make_url(values["DATABASE_URL"])
    migrator_url = make_url(values["MIGRATION_DATABASE_URL"])
    if (
        app_url.username != APP_USER
        or migrator_url.username != MIGRATOR_USER
        or not app_url.password
        or not migrator_url.password
    ):
        raise RuntimeError(".env 中的 MySQL 账户不符合项目最小权限配置")
    if not args.switch_only:
        root_password = read_root_password(args.gui_password)
        configure_accounts(
            root_password,
            app_url.password,
            migrator_url.password,
            TARGET_DATABASE,
        )
    updated = replace_database_urls(values)
    try:
        write_env(updated)
        run_migrations(updated)
        version, table_count = verify_app_account(
            app_url.password,
            TARGET_DATABASE,
        )
    except Exception:
        ENV_PATH.write_text(original_content, encoding="utf-8")
        raise
    if args.revoke_legacy_access:
        revoke_database_access(root_password, "medicine")

    print(
        f"SUCCESS database={TARGET_DATABASE} "
        f"MySQL={version} tables={table_count}"
    )
    print("旧 medicine 数据库未删除、未改表、未迁移数据。")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FAILED {type(exc).__name__}: {exc}")
        raise
