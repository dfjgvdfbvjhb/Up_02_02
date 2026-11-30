# Настройка GitHub: Up_02_02

Репозиторий: [dfjgvdfbvjhb/Up_02_02](https://github.com/dfjgvdfbvjhb/Up_02_02). Эта инструкция описывает нужные настройки; наличие действующей защиты, доски, вехи и успешного прогона нужно проверить на GitHub.

## Подготовка и первый прогон

Работайте в клоне репозитория, не в каталоге с рабочей базой. До коммита проверьте `git status --short` и `git diff --cached --stat`: в историю не должны попасть `.venv`, `data/`, `.env`, куки, учебные отчёты и презентации. `.gitignore` не убирает файлы, которые ранее уже попали в историю. `.env.example` можно хранить в Git.

В активном окружении Python 3.11 установите зависимости и hook. Hook включается отдельно в каждом клоне, а настройки и команды хранятся в репозитории.

```text
python -m pip install -r requirements.txt
python -m pre_commit install
python -m pre_commit run --all-files
python -m compileall -q src tests run.py
python -m pytest --cov=app --cov-report=term-missing
```

Если репозиторий уже содержит коммиты, сохраняйте его историю: создайте Issue, откройте `feature/<номер>-github-infrastructure` от `main` и подготовьте PR с `Closes #<номер>`. Не используйте force-push. Если в репозитории ещё нет веток, первый коммит создаёт `main`: после его публикации включите защиту для всей дальнейшей работы. Если уже активна Branch Protection, не отключайте её для переноса файлов.

Workflow [CI](https://github.com/dfjgvdfbvjhb/Up_02_02/actions/workflows/ci.yml) запускается на PR в `main`, на push в `main` и `feature/**`. Задание `quality` проверяет компиляцию, Ruff lint, Ruff format и тесты. Артефакт `coverage-report` содержит лог тестов, JUnit XML и отчёт покрытия; после зелёного прогона в нём также есть `coverage.svg`. Шаблоны Issue и PR доступны после появления файлов `.github/` в основной ветке.

## Branch Protection

В [Settings → Branches](https://github.com/dfjgvdfbvjhb/Up_02_02/settings/branches) проверьте существующее правило для `main` либо добавьте его. Включите **Require a pull request before merging** с одним обязательным одобрением, **Require status checks to pass before merging** с проверкой `quality` из фактически выполненного CI и **Do not allow bypassing the above settings**. Оставьте принудительные пуши и удаление ветки запрещёнными. При выборе проверки не подставляйте имя workflow `CI` вместо имени задания `quality`. Если проверка ещё не появилась в настройках, сперва запустите workflow на сервере. Для approve нужен другой участник с доступом: автор не может одобрить свой PR. Если правила недоступны для текущего тарифа и видимости репозитория, не меняйте видимость без согласования.

## GitHub Projects и веха

В [Projects репозитория](https://github.com/dfjgvdfbvjhb/Up_02_02/projects) привяжите существующий проект или создайте доску **Secure File Vault — MVP**. В представлении Board сгруппируйте карточки по полю `Status`; в настройках поля задайте в таком порядке `Backlog`, `Ready`, `In Progress`, `Code Review`, `QA`, `Done`. Отдельно в [Issues → Milestones](https://github.com/dfjgvdfbvjhb/Up_02_02/milestones) заведите открытую веху `v0.1.0`, если её ещё нет. Привяжите к ней реальные Issue и добавьте их на доску. Сценарии переходов и темы карточек — в [плане Kanban](kanban.md).

## Подтверждения для отчёта

Сохраните ссылку и скриншот правила `main`, доски и фактической истории движения карточек, зелёного CI и артефакта покрытия. Отдельно приложите ссылки на реальный PR с двумя замечаниями, исправлениями и approve, а после QA — на тег и релиз `v0.1.0`. Примеры, шаблоны и локальные проверки не заменяют эти подтверждения.
