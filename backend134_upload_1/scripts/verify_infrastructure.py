"""验证数据库、Redis、迁移和最小权限账户，不输出任何密钥。"""

import argparse

from sqlalchemy import text
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from core.config import settings
from core.redis_client import redis_client


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database")
    args = parser.parse_args()
    url = make_url(settings.database_url)
    if args.database:
        url = url.set(database=args.database)
    engine = create_engine(url, pool_pre_ping=True)
    with engine.connect() as connection:
        version, database, current_user = connection.execute(
            text("SELECT VERSION(), DATABASE(), CURRENT_USER()")
        ).one()
        table_count = connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema=DATABASE()"
            )
        ).scalar_one()
        grants = [
            row[0]
            for row in connection.execute(
                text("SHOW GRANTS FOR CURRENT_USER()")
            )
        ]
        tables = [
            row[0]
            for row in connection.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema=DATABASE() ORDER BY table_name"
                )
            )
        ]
        revision = None
        if "alembic_version" in tables:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one_or_none()
        nonempty_tables = {}
        for table in tables:
            if table == "alembic_version":
                continue
            count = connection.execute(
                text(f"SELECT COUNT(*) FROM `{table}`")
            ).scalar_one()
            if count:
                nonempty_tables[table] = count

    print(f"DIALECT={engine.dialect.name}")
    print(f"MYSQL_VERSION={version}")
    print(f"DATABASE={database}")
    print(f"CURRENT_USER={current_user}")
    print(f"TABLES={table_count}")
    print(f"ALEMBIC_REVISION={revision or 'EMPTY'}")
    print(f"TABLE_NAMES={','.join(tables)}")
    print(
        "NONEMPTY_TABLES="
        + ",".join(
            f"{table}:{count}"
            for table, count in nonempty_tables.items()
        )
    )
    print(f"GRANTS={' | '.join(grants)}")
    print(f"REDIS_PING={redis_client.ping()}")


if __name__ == "__main__":
    main()
