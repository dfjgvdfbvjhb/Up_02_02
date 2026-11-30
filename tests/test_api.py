import base64

from fastapi.testclient import TestClient

from app import database, main, storage

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+Xv2YAAAAASUVORK5CYII="
)


def test_startup_and_file_workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "files.db")
    monkeypatch.setattr(database, "ensure_directories", lambda: None)
    monkeypatch.setattr(storage, "FILES_DIR", tmp_path / "files")
    monkeypatch.setattr(main, "USER_QUOTA", 100)
    monkeypatch.setattr(main, "MAX_FILE_SIZE", 90)
    with TestClient(main.app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/static/app.js").status_code == 200
        assert client.get("/openapi.json").status_code == 200
        assert client.get("/api/files").status_code == 401
        account = {"username": "demo", "password": "training-pass"}
        register = client.post(
            "/auth/register", data={**account, "password_confirm": account["password"]}
        )
        assert register.status_code == 200
        assert 'id="file-list"' in register.text
        for name, data, expected in [
            ("notes.exe", b"hello", 400),
            ("picture.png", b"plain text", 400),
            ("huge.txt", b"a" * 91, 413),
        ]:
            failure = client.post("/api/files/upload", files={"file": (name, data)})
            assert failure.status_code == expected
        response = client.post("/api/files/upload", files={"file": ("tiny.png", PNG)})
        assert response.status_code == 201
        stored = response.json()["file"]
        file_url = f"/api/files/{stored['id']}"
        assert client.get("/api/files").json()["used_bytes"] == len(PNG)
        assert client.get(stored["download_url"]).content == PNG
        overflow = client.post("/api/files/upload", files={"file": ("more.txt", b"a" * 80)})
        assert overflow.status_code == 413
        assert client.post("/auth/logout").status_code == 200
        other_user = {"username": "other", "password": "training-pass"}
        other_register = client.post(
            "/auth/register", data={**other_user, "password_confirm": other_user["password"]}
        )
        assert other_register.status_code == 200
        assert client.get(stored["download_url"]).status_code == 404
        assert client.delete(file_url).status_code == 404
        assert client.post("/auth/logout").status_code == 200
        assert client.post("/auth/login", data=account).status_code == 200
        assert client.delete(file_url).status_code == 200
        assert client.get("/api/files").json()["used_bytes"] == 0
        assert not list((tmp_path / "files").glob("*/*"))
