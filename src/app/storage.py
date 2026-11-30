from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from .config import ALLOWED_EXTENSIONS, FILES_DIR
from .database import add_file, get_connection, usage_in_transaction
from .quota import can_accept_upload, remaining_quota

LOGGER = logging.getLogger(__name__)
TOMBSTONE_SUFFIX = ".deleting"


class QuotaExceeded(ValueError):
    def __init__(self, available: int) -> None:
        self.available = available
        super().__init__(f"Квота пользователя превышена: доступно {available} байт")


def file_path(user_id: str, file_id: str, extension: str) -> Path:
    if (
        not re.fullmatch(r"[A-Za-z0-9_-]{3,32}", user_id)
        or not re.fullmatch(r"[0-9a-f]{32}", file_id)
        or extension not in ALLOWED_EXTENSIONS
    ):
        raise ValueError("Invalid storage key")
    return FILES_DIR / user_id / f"{file_id}{extension}"


def save_file(
    user_id: str, name: str, extension: str, mime_type: str, data: bytes, quota: int
) -> dict:
    file_id = uuid.uuid4().hex
    path = file_path(user_id, file_id, extension)
    record = {
        "id": file_id,
        "user_id": user_id,
        "original_name": name[:255],
        "extension": extension,
        "mime_type": mime_type,
        "size_bytes": len(data),
    }
    created = False
    try:
        with get_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            used = usage_in_transaction(connection, user_id)
            if not can_accept_upload(used, len(data), quota):
                raise QuotaExceeded(remaining_quota(used, quota))
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                created = True
                stream.write(data)
            add_file(connection, record)
    except Exception:
        if created:
            path.unlink(missing_ok=True)
        raise
    return record


def discard_tombstone(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        LOGGER.exception("Could not purge deleted file; startup will retry")


def remove_stored_file(file_id: str, user_id: str) -> bool:
    staged = None
    try:
        with get_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT extension FROM files WHERE id = ? AND user_id = ?", (file_id, user_id)
            ).fetchone()
            if row is None:
                return False
            original = file_path(user_id, file_id, row["extension"])
            tombstone = original.with_name(original.name + TOMBSTONE_SUFFIX)
            if original.exists():
                original.rename(tombstone)
            if tombstone.exists():
                staged = tombstone, original
            connection.execute("DELETE FROM files WHERE id = ? AND user_id = ?", (file_id, user_id))
    except Exception:
        if staged is not None:
            staged[0].rename(staged[1])
        raise
    if staged is not None:
        discard_tombstone(staged[0])
    return True


def recover_deletions() -> None:
    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        for tombstone in FILES_DIR.glob(f"*/*{TOMBSTONE_SUFFIX}"):
            original = tombstone.with_name(tombstone.name.removesuffix(TOMBSTONE_SUFFIX))
            try:
                expected = file_path(original.parent.name, original.stem, original.suffix)
            except ValueError:
                continue
            if original != expected:
                continue
            row = connection.execute(
                "SELECT user_id FROM files WHERE id = ? AND extension = ?",
                (original.stem, original.suffix),
            ).fetchone()
            if (
                row is None
                or original != file_path(row["user_id"], original.stem, original.suffix)
                or original.exists()
            ):
                discard_tombstone(tombstone)
            else:
                tombstone.rename(original)
