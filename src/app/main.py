from __future__ import annotations

import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import PurePosixPath

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

from .auth import create_session_token, hash_password, verify_password
from .body_limit import UploadBodyLimit
from .config import ALLOWED_EXTENSIONS, BASE_DIR, MAX_FILE_SIZE, MAX_UPLOAD_BODY, USER_QUOTA
from .database import (
    create_session,
    create_user,
    delete_session,
    get_file,
    get_user,
    get_user_usage,
    get_username_by_session,
    init_db,
    list_files,
)
from .file_validation import FileValidationError, validate_file
from .storage import QuotaExceeded, file_path, recover_deletions, remove_stored_file, save_file

SESSION_COOKIE = "session_token"
SESSION_MAX_AGE = 7 * 24 * 60 * 60
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,32}$")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await run_in_threadpool(init_db)
    await run_in_threadpool(recover_deletions)
    yield


app = FastAPI(title="Secure File Vault", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    UploadBodyLimit,
    limit=MAX_UPLOAD_BODY,
    reject=JSONResponse({"detail": "Запрос загрузки слишком большой"}, status_code=413),
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


def normalize_username(username: str) -> str:
    normalized = username.strip()
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError("Логин: 3–32 символа, только латинские буквы, цифры, _ и -")
    return normalized


def current_user(request: Request) -> str | None:
    token = request.cookies.get(SESSION_COOKIE)
    return get_username_by_session(token) if token else None


def require_user(request: Request) -> str:
    username = current_user(request)
    if username is None:
        raise HTTPException(status_code=401, detail="Войдите в аккаунт")
    return username


def serialize_file(row) -> dict:
    return {
        "id": row["id"],
        "original_name": row["original_name"],
        "extension": row["extension"],
        "mime_type": row["mime_type"],
        "size_bytes": row["size_bytes"],
        "created_at": row["created_at"],
        "download_url": f"/api/files/{row['id']}/download",
    }


def render_index(
    request: Request,
    username: str | None = None,
    auth_error: str | None = None,
    auth_mode: str = "login",
    status_code: int = 200,
):
    files = [serialize_file(row) for row in list_files(username)] if username else []
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "authenticated": username is not None,
            "username": username,
            "files": files,
            "used_bytes": get_user_usage(username) if username else 0,
            "quota_bytes": USER_QUOTA,
            "max_file_size": MAX_FILE_SIZE,
            "allowed_extensions": sorted(ALLOWED_EXTENSIONS),
            "auth_error": auth_error,
            "auth_mode": auth_mode,
        },
        status_code=status_code,
    )


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return render_index(request, current_user(request))


@app.post("/auth/register", response_class=HTMLResponse)
def register(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    password_confirm: str = Form(""),
):
    try:
        normalized_username = normalize_username(username)
        if len(password) < 8:
            raise ValueError("Пароль должен содержать минимум 8 символов")
        if len(password) > 128:
            raise ValueError("Пароль не должен превышать 128 символов")
        if password != password_confirm:
            raise ValueError("Пароли не совпадают")
    except ValueError as error:
        return render_index(request, auth_error=str(error), auth_mode="register", status_code=400)

    if not create_user(normalized_username, hash_password(password)):
        return render_index(
            request,
            auth_error="Такой логин уже зарегистрирован",
            auth_mode="register",
            status_code=409,
        )

    token = create_session_token()
    create_session(token, normalized_username)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
    )
    return response


@app.post("/auth/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
):
    try:
        normalized_username = normalize_username(username)
    except ValueError:
        return render_index(
            request,
            auth_error="Проверьте логин и пароль",
            auth_mode="login",
            status_code=400,
        )

    user = get_user(normalized_username)
    if user is None or not verify_password(password, user["password_hash"]):
        return render_index(
            request, auth_error="Неверный логин или пароль", auth_mode="login", status_code=401
        )

    token = create_session_token()
    create_session(token, normalized_username)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
    )
    return response


@app.post("/auth/logout")
def logout(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        delete_session(token)
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(SESSION_COOKIE)
    return response


@app.get("/api/files")
def get_files(request: Request):
    username = require_user(request)
    return {
        "user_id": username,
        "used_bytes": get_user_usage(username),
        "quota_bytes": USER_QUOTA,
        "files": [serialize_file(row) for row in list_files(username)],
    }


@app.post("/api/files/upload", status_code=201)
async def upload_file(request: Request, file: UploadFile = File(...)):
    username = await run_in_threadpool(require_user, request)
    original_name = PurePosixPath((file.filename or "").replace("\\", "/")).name
    data = await file.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail=f"Лимит файла: {MAX_FILE_SIZE} байт")

    try:
        extension, detected_mime = await run_in_threadpool(
            validate_file, original_name, data, ALLOWED_EXTENSIONS
        )
        record = await run_in_threadpool(
            save_file, username, original_name, extension, detected_mime, data, USER_QUOTA
        )
    except FileValidationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except QuotaExceeded as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except (OSError, sqlite3.OperationalError) as error:
        raise HTTPException(status_code=503, detail="Хранилище недоступно") from error

    file_id = record["id"]
    return {
        "message": "Файл загружен",
        "file": {
            **{key: value for key, value in record.items() if key != "user_id"},
            "download_url": f"/api/files/{file_id}/download",
        },
    }


@app.get("/api/files/{file_id}/download")
def download_file(request: Request, file_id: str):
    username = require_user(request)
    row = get_file(file_id, username)
    if row is None:
        raise HTTPException(status_code=404, detail="Файл не найден")
    path = file_path(username, file_id, row["extension"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Файл не найден")
    return FileResponse(path, media_type=row["mime_type"], filename=row["original_name"])


@app.delete("/api/files/{file_id}")
def remove_file(request: Request, file_id: str):
    username = require_user(request)
    try:
        removed = remove_stored_file(file_id, username)
    except (OSError, sqlite3.OperationalError) as error:
        raise HTTPException(status_code=503, detail="Не удалось удалить файл") from error
    if not removed:
        raise HTTPException(status_code=404, detail="Файл не найден")
    return {"message": "Файл удалён", "id": file_id}
