from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path


class FileValidationError(ValueError):
    """Raised when an uploaded file does not pass validation."""


EXTENSION_MIME_MAP: dict[str, set[str]] = {
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".gif": {"image/gif"},
    ".webp": {"image/webp"},
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain"},
    ".csv": {"text/csv", "text/plain"},
    ".json": {"application/json"},
    ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    ".zip": {"application/zip"},
}


def _is_text(data: bytes) -> bool:
    if not data or b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def sniff_mime(data: bytes, *, detect_json: bool = True) -> str:
    """Detect a MIME type using file signatures and safe container inspection."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
                if "word/document.xml" in names and "[Content_Types].xml" in names:
                    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        except zipfile.BadZipFile:
            return "application/octet-stream"
        return "application/zip"
    if _is_text(data):
        if not detect_json:
            return "text/plain"
        try:
            json.loads(data.decode("utf-8"))
            return "application/json"
        except (ValueError, RecursionError):
            return "text/plain"
    return "application/octet-stream"


def validate_file(filename: str, data: bytes, allowed_extensions: set[str]) -> tuple[str, str]:
    """Validate extension and content-derived MIME type; return normalized values."""
    if not filename or not filename.strip():
        raise FileValidationError("Имя файла не может быть пустым")

    extension = Path(filename).suffix.lower()
    if extension not in allowed_extensions:
        allowed = ", ".join(sorted(allowed_extensions))
        raise FileValidationError(f"Недопустимое расширение. Разрешены: {allowed}")
    if not data:
        raise FileValidationError("Нельзя загрузить пустой файл")

    detected_mime = sniff_mime(data, detect_json=extension not in {".txt", ".csv"})
    if detected_mime not in EXTENSION_MIME_MAP[extension]:
        raise FileValidationError(
            f"Тип содержимого не соответствует расширению: обнаружен {detected_mime}"
        )
    return extension, detected_mime
