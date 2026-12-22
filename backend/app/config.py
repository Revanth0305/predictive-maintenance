import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


DATA_DIR = Path(os.getenv("APP_DATA_DIR", str(BASE_DIR / "data")))
MODEL_DIR = Path(os.getenv("MODEL_DIR", str(DATA_DIR / "models")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = _normalize_database_url(
    os.getenv("DATABASE_URL", f"sqlite:///{(DATA_DIR / 'pulseguard.db').as_posix()}")
)

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
    ).split(",")
    if origin.strip()
]

MAX_UPLOAD_MB = float(os.getenv("MAX_UPLOAD_MB", "10"))
DEFAULT_ALERT_THRESHOLD = float(os.getenv("DEFAULT_ALERT_THRESHOLD", "0.50"))
DEMO_SEED_ON_STARTUP = os.getenv("DEMO_SEED_ON_STARTUP", "true").lower() in {
    "1",
    "true",
    "yes",
}
APP_VERSION = "1.0.0"
