import asyncio
import io
import sqlite3
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from app import database, storage
from app.body_limit import UploadBodyLimit
from app.file_validation import validate_file


class ValidationTests(unittest.TestCase):
    def test_numeric_text_and_csv(self):
        for name, data in [("notes.txt", b"123"), ("value.csv", b"42\n")]:
            self.assertEqual(validate_file(name, data, {".txt", ".csv"})[1], "text/plain")

    def test_empty_zip_container(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            self.assertEqual(archive.namelist(), [])
        mime = validate_file("empty.zip", buffer.getvalue(), {".zip"})[1]
        self.assertEqual(mime, "application/zip")


class StorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        db_patch = patch.object(database, "DATABASE_PATH", self.root / "files.db")
        dir_patch = patch.object(database, "ensure_directories")
        fs_patch = patch.object(storage, "FILES_DIR", self.root / "files")
        for item in (db_patch, dir_patch, fs_patch):
            item.start()
            self.addCleanup(item.stop)
        database.init_db()
        database.create_user("demo", "hash")

    def save(self):
        return storage.save_file("demo", "item.txt", ".txt", "text/plain", b"hello!", 10)

    def test_quota_is_atomic_for_two_uploads(self):
        def attempt(_index):
            try:
                self.save()
            except storage.QuotaExceeded:
                return False
            return True

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sorted(workers.map(attempt, range(2))), [False, True])
        self.assertEqual(database.get_user_usage("demo"), 6)
        self.assertEqual(len(list(storage.FILES_DIR.glob("*/*.txt"))), 1)

    def test_legacy_schema_drops_absolute_path_and_keeps_file(self):
        record = self.save()
        with database.get_connection() as connection:
            connection.execute("ALTER TABLE files ADD COLUMN stored_path TEXT")
            connection.execute("UPDATE files SET stored_path = ?", (r"C:\old\root\file.txt",))
        database.init_db()
        database.init_db()
        row = database.get_file(record["id"], "demo")
        self.assertNotIn("stored_path", row.keys())
        path = storage.file_path("demo", record["id"], ".txt")
        self.assertEqual(path.read_bytes(), b"hello!")
        with database.get_connection() as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE files SET user_id = 'nobody'")

    def test_failed_move_preserves_record_and_file(self):
        file_id = self.save()["id"]
        path = storage.file_path("demo", file_id, ".txt")
        with patch.object(Path, "rename", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                storage.remove_stored_file(file_id, "demo")
        self.assertIsNotNone(database.get_file(file_id, "demo"))
        self.assertTrue(path.is_file())

    def test_startup_recovers_interrupted_deletion(self):
        file_id = self.save()["id"]
        path = storage.file_path("demo", file_id, ".txt")
        pending = path.rename(path.with_name(path.name + storage.TOMBSTONE_SUFFIX))
        storage.recover_deletions()
        self.assertTrue(path.is_file())
        self.assertFalse(pending.exists())
        self.assertTrue(storage.remove_stored_file(file_id, "demo"))
        self.assertFalse(path.exists())
        self.assertIsNone(database.get_file(file_id, "demo"))

    def test_metadata_write_failure_cleans_file(self):
        with patch.object(storage, "add_file", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                self.save()
        self.assertEqual(database.list_files("demo"), [])
        self.assertEqual(list(storage.FILES_DIR.glob("*/*.txt")), [])


class BodyLimitTests(unittest.TestCase):
    def exercise(self, chunks, headers=()):
        seen = []
        messages = iter(
            {"type": "http.request", "body": chunk, "more_body": index < len(chunks) - 1}
            for index, chunk in enumerate(chunks)
        )

        async def receive():
            return next(messages)

        async def send(message):
            seen.append(message)

        async def reject(_scope, _receive, send):
            await send(413)

        async def app(_scope, receive, send):
            while True:
                message = await receive()
                await send(message["body"])
                if not message["more_body"]:
                    break

        scope = {
            "type": "http",
            "path": "/api/files/upload",
            "method": "POST",
            "headers": headers,
        }
        asyncio.run(UploadBodyLimit(app, 8, reject)(scope, receive, send))
        return seen

    def test_rejects_oversize_before_parsing(self):
        self.assertEqual(self.exercise([], [(b"content-length", b"9")]), [413])
        self.assertEqual(self.exercise([b"1234", b"56789"]), [413])

    def test_replays_exact_limit(self):
        self.assertEqual(self.exercise([b"1234", b"5678"]), [b"12345678"])
