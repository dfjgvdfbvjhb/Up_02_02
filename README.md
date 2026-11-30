# Secure File Vault — модуль 5

Локальный веб-модуль на FastAPI: регистрация, cookie-сессии и загрузка, просмотр, скачивание и удаление собственных файлов. По умолчанию максимальный размер файла — 10 MiB, квота — 50 MiB на пользователя. Поддерживаемые форматы: PNG, JPEG, GIF, WebP, PDF, TXT, CSV, JSON, DOCX и ZIP.

[![CI — main](https://github.com/dfjgvdfbvjhb/Up_02_02/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/dfjgvdfbvjhb/Up_02_02/actions/workflows/ci.yml)

После первого успешного прогона отчёт покрытия и SVG-бейдж доступны в артефакте `coverage-report` соответствующего запуска. Скриншоты интерфейса следует снять при браузерной приёмке по [QA-чек-листу](docs/qa-checklist.md).

## Запуск

Python 3.11+. Создайте виртуальное окружение и установите зависимости. На Windows в PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

На Linux или macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

Откройте <http://127.0.0.1:8000>; документация API — <http://127.0.0.1:8000/docs>. `MAX_FILE_SIZE` и `USER_QUOTA` — положительные целые числа в байтах, `FILE_STORAGE_DATA_DIR` — каталог данных. Их нужно задать как переменные окружения; `.env.example` служит образцом и не загружается автоматически. При обновлении существующей установки сохраните резервную копию `data/` при остановленном сервере, затем запустите модуль для автоматической миграции. При переносе копируйте весь каталог `data/`.

## Пример API

Команды для Bash; на Windows используйте именно `curl.exe`, если `curl` — алиас PowerShell. `vault_demo` — одноразовая тестовая учётная запись. При повторном запуске смените логин или войдите существующим.

```bash
base=http://127.0.0.1:8000
printf 'Тестовый файл\n' > example.txt
curl -i -c cookies.txt --data-urlencode 'username=vault_demo' \
  --data-urlencode 'password=demo-password-01' \
  --data-urlencode 'password_confirm=demo-password-01' "$base/auth/register"
curl -b cookies.txt -F 'file=@example.txt' "$base/api/files/upload"
curl -b cookies.txt "$base/api/files"
```

Скопируйте `id` из результата загрузки. Ниже скачивание, удаление и выход:

```bash
id=ВСТАВЬТЕ_ID
curl -b cookies.txt -o downloaded.txt "$base/api/files/$id/download"
curl -b cookies.txt -X DELETE "$base/api/files/$id"
curl -i -b cookies.txt -c cookies.txt -X POST "$base/auth/logout"
```

`POST /auth/login` принимает поля `username` и `password` и выдаёт cookie через `Set-Cookie`. Регистрация, вход и выход на успехе возвращают редирект `303`; загрузка — `201`; список, скачивание и удаление — `200`. Нет сессии — `401`, файл недоступен — `404`, тип не разрешён — `400`, превышен лимит — `413`, хранилище недоступно — `503`.

## Проверки

В активированном окружении выполните следующие команды. На Windows можно заменить `python` на `.\.venv\Scripts\python.exe`.

```bash
python -m pre_commit install
python -m pre_commit run --all-files
python -m ruff check src tests run.py
python -m ruff format --check src tests run.py
python -m pytest --cov=app --cov-report=term-missing --cov-report=html:htmlcov
```

Pre-commit устанавливается только в Git-репозитории. На CI тестовый запуск проверяет старт FastAPI и основной сценарий API; CI сохраняет логи, JUnit XML и отчёт покрытия в `coverage-report`.

## Архитектура и материалы сдачи

[Архитектура и диаграммы](docs/architecture.md), [QA-чек-лист](docs/qa-checklist.md), [Release Notes](docs/release-notes.md), [ретроспектива](docs/retrospective.md), [подготовка публичной защиты](docs/defense.md), [настройка GitHub](docs/remote-setup.md), [Kanban и веха](docs/kanban.md).

Приложение предназначено для локального MVP. Для публичного размещения нужны, среди прочего, HTTPS с Secure-cookie, CSRF-защита, ограничение частоты запросов, политика резервного копирования и антивирусная проверка. Интерфейс показывает метку расширения вместо превью содержимого.
