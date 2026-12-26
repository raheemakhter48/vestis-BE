import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    environment: str
    db: str
    postgres_url: str
    redis_url: str
    queue: str

    @property
    def internal(self):
        return self.environment in {"local", "test"}

    @property
    def production(self):
        return not self.internal

    @classmethod
    def load(cls):
        env = os.getenv("VESTIS_ENV", "local")
        if env not in {"local", "test", "staging", "production"}:
            raise ValueError("Invalid VESTIS_ENV")
        url = os.getenv("VESTIS_DATABASE_URL", "").replace(
            "postgresql://", "postgresql+psycopg://", 1
        )
        redis = os.getenv("VESTIS_REDIS_URL", "")
        queue = os.getenv("VESTIS_QUEUE", "local")
        if url and not url.startswith("postgresql+psycopg://"):
            raise ValueError("Use a PostgreSQL connection URL")
        if queue not in ("local", "celery") or (queue == "celery" and not redis):
            raise ValueError("Configure a queue and Redis broker")
        if env in {"production", "staging"} and (not url or queue != "celery"):
            raise ValueError(
                "Deployed environments require PostgreSQL and Celery with Redis"
            )
        return cls(
            env, os.getenv("DRAPE_DB", str(ROOT / "pilot.sqlite3")), url, redis, queue
        )


options = Settings.load()
