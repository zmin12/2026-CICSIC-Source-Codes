"""导出前后端联调使用的 OpenAPI 契约快照。"""

import json
import os
from pathlib import Path


os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite:///./.openapi_export.db")
os.environ.setdefault(
    "MIGRATION_DATABASE_URL",
    "sqlite:///./.openapi_export.db",
)
os.environ["DATABASE_PASSWORD_CREDENTIAL"] = ""
os.environ["MIGRATION_DATABASE_PASSWORD_CREDENTIAL"] = ""
os.environ.setdefault("JWT_SECRET_KEY", "openapi-export-only")

from main import app  # noqa: E402


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "docs" / "openapi.json"


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"OpenAPI 契约已导出：{OUTPUT_PATH}")


if __name__ == "__main__":
    main()
