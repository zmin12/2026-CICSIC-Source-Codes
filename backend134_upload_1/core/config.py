import os

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

from core.credential_store import read_secret


load_dotenv()


DEFAULT_DATABASE_URL = (
    "mysql+pymysql://root:password@127.0.0.1:3306/medicine?charset=utf8mb4"
)


def resolve_database_url(url_value: str, credential_target: str) -> str:
    if not credential_target or not url_value.startswith("mysql"):
        return url_value
    password = read_secret(credential_target)
    return make_url(url_value).set(password=password).render_as_string(
        hide_password=False
    )


class Settings:
    app_env = os.getenv("APP_ENV", "development").lower()
    database_url = resolve_database_url(
        os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL),
        os.getenv("DATABASE_PASSWORD_CREDENTIAL", ""),
    )
    migration_database_url = resolve_database_url(
        os.getenv("MIGRATION_DATABASE_URL", database_url),
        os.getenv("MIGRATION_DATABASE_PASSWORD_CREDENTIAL", ""),
    )
    jwt_secret_key = os.getenv("JWT_SECRET_KEY", "dev-only-change-me")
    jwt_algorithm = "HS256"
    access_token_minutes = int(os.getenv("ACCESS_TOKEN_MINUTES", "60"))
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    redis_timeout_seconds = float(os.getenv("REDIS_TIMEOUT_SECONDS", "0.3"))
    mysql_pool_recycle_seconds = int(
        os.getenv("MYSQL_POOL_RECYCLE_SECONDS", "1800")
    )
    today_tasks_cache_seconds = int(
        os.getenv("TODAY_TASKS_CACHE_SECONDS", "60")
    )
    reminder_lock_seconds = int(os.getenv("REMINDER_LOCK_SECONDS", "300"))
    task_scan_batch_size = int(os.getenv("TASK_SCAN_BATCH_SIZE", "500"))
    timezone = os.getenv("APP_TIMEZONE", "Asia/Shanghai")
    cors_origins = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
        ).split(",")
        if origin.strip()
    ]
    trusted_proxy_ips = {
        address.strip()
        for address in os.getenv("TRUSTED_PROXY_IPS", "").split(",")
        if address.strip()
    }
    ocr_provider = os.getenv("OCR_PROVIDER", "cnocr")
    ocr_upload_dir = os.getenv("OCR_UPLOAD_DIR", "uploads/ocr")
    ocr_max_file_bytes = int(os.getenv("OCR_MAX_FILE_BYTES", str(10 * 1024 * 1024)))
    ocr_max_pixels = int(os.getenv("OCR_MAX_PIXELS", "20000000"))
    ocr_storage_key = os.getenv("OCR_STORAGE_KEY")
    ocr_require_encryption = (
        os.getenv("OCR_REQUIRE_ENCRYPTION", "true").lower() == "true"
    )
    ocr_processing_timeout_seconds = int(
        os.getenv("OCR_PROCESSING_TIMEOUT_SECONDS", "300")
    )
    reminder_window_minutes = int(os.getenv("REMINDER_WINDOW_MINUTES", "30"))
    auto_create_tables = os.getenv("AUTO_CREATE_TABLES", "false").lower() == "true"
    login_rate_limit_attempts = int(
        os.getenv("LOGIN_RATE_LIMIT_ATTEMPTS", "10")
    )
    login_rate_limit_window_seconds = int(
        os.getenv("LOGIN_RATE_LIMIT_WINDOW_SECONDS", "300")
    )
    account_lock_attempts = int(os.getenv("ACCOUNT_LOCK_ATTEMPTS", "5"))
    account_lock_minutes = int(os.getenv("ACCOUNT_LOCK_MINUTES", "15"))
    password_reset_token_minutes = int(
        os.getenv("PASSWORD_RESET_TOKEN_MINUTES", "15")
    )
    password_reset_request_cooldown_seconds = int(
        os.getenv("PASSWORD_RESET_REQUEST_COOLDOWN_SECONDS", "60")
    )
    password_reset_expose_token = (
        os.getenv("PASSWORD_RESET_EXPOSE_TOKEN", "false").lower() == "true"
    )
    scheduler_lease_key = os.getenv(
        "SCHEDULER_LEASE_KEY", "lease:medicine:scheduler"
    )
    scheduler_lease_seconds = int(os.getenv("SCHEDULER_LEASE_SECONDS", "90"))
    scheduler_lease_renew_seconds = int(
        os.getenv("SCHEDULER_LEASE_RENEW_SECONDS", "30")
    )

    def validate_security(self):
        secret = self.jwt_secret_key.strip()
        if self.app_env == "test":
            return
        if (
            secret == "dev-only-change-me"
            or secret.startswith("replace-with-")
            or len(secret) < 32
        ):
            raise RuntimeError(
                "JWT_SECRET_KEY必须配置为至少32字符的随机密钥"
            )
        if self.database_url == DEFAULT_DATABASE_URL:
            raise RuntimeError("DATABASE_URL仍是默认占位连接，拒绝启动")
        if (
            self.app_env == "production"
            and make_url(self.database_url).username == "root"
        ):
            raise RuntimeError("生产环境禁止使用MySQL root账户运行应用")
        if self.app_env == "production" and self.password_reset_expose_token:
            raise RuntimeError("生产环境禁止通过接口返回密码重置令牌")
        if self.ocr_require_encryption and not self.ocr_storage_key:
            raise RuntimeError("启用OCR加密时必须配置OCR_STORAGE_KEY")
        if self.scheduler_lease_renew_seconds >= self.scheduler_lease_seconds:
            raise RuntimeError("调度器租约续期间隔必须小于租约有效期")


settings = Settings()
