from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("FILE_STORAGE_DATA_DIR", BASE_DIR / "data")).resolve()
FILES_DIR = DATA_DIR / "files"
DATABASE_PATH = DATA_DIR / "files.db"


def positive_limit(name: str, default: int) -> int:
    value = int(os.getenv(name, default))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


MAX_FILE_SIZE = positive_limit("MAX_FILE_SIZE", 10 * 1024 * 1024)
USER_QUOTA = positive_limit("USER_QUOTA", 50 * 1024 * 1024)
MAX_UPLOAD_BODY = MAX_FILE_SIZE + 64 * 1024  # Leave room for multipart framing.
ALLOWED_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".pdf",
    ".txt",
    ".csv",
    ".json",
    ".docx",
    ".zip",
}


def ensure_directories() -> None:
    FILES_DIR.mkdir(parents=True, exist_ok=True)
