from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from core.config import settings


engine_options = {"pool_pre_ping": True}
if settings.database_url.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
elif settings.database_url.startswith("mysql"):
    engine_options["pool_recycle"] = settings.mysql_pool_recycle_seconds
    engine_options["connect_args"] = {
        "init_command": "SET time_zone = '+08:00'",
    }

engine = create_engine(settings.database_url, **engine_options)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
