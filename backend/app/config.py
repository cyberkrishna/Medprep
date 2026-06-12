from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App
    app_name: str = "MedPrep Analytics API"
    debug: bool = False

    # MongoDB
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "medprep"

    # Auth
    google_client_id: str = ""
    # Dev-only login (email + name, no Google). NEVER enable in production.
    auth_dev_mode: bool = False
    # Email + password login (accounts pre-created via scripts/create_users.py).
    # Safe for shared tester deployments; on by default.
    auth_password_mode: bool = True
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 60 * 24  # 24h

    # Comma-separated list of emails that get the admin role on login
    admin_emails: str = ""

    # CORS — comma-separated list of allowed frontend origins.
    # In production set this to your Vercel URL(s), e.g.
    #   CORS_ORIGINS=https://medprep.vercel.app,https://medprep-yourname.vercel.app
    frontend_origin: str = "http://localhost:5173"
    cors_origins: str = ""

    # Test engine
    submit_grace_seconds: int = 30  # leeway after end_time before rejecting answers

    # Weak topic thresholds (from spec: accuracy < 60%, attempts >= 5)
    weak_topic_accuracy_threshold: float = 0.60
    weak_topic_min_attempts: int = 5

    class Config:
        env_file = ".env"

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def allowed_origins(self) -> list[str]:
        """All origins permitted by CORS: the dev origin plus any from
        CORS_ORIGINS. Supports a literal '*' to allow any origin."""
        origins = {self.frontend_origin}
        origins.update(o.strip() for o in self.cors_origins.split(",") if o.strip())
        if "*" in origins:
            return ["*"]
        return sorted(o for o in origins if o)


@lru_cache
def get_settings() -> Settings:
    return Settings()
