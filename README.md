# TaskFlow API — учебный проект для ПР4 «Практики DevOps в современных методологиях разработки»

Репозиторий демонстрирует полный цикл CI/CD для упрощённого REST API системы
управления проектами и задачами: код → линтер → тесты → Docker-образ →
staging → приёмочные тесты → ручное подтверждение → production.

Проект намеренно небольшой: бизнес-логика хранится в памяти процесса, зато
инфраструктурная часть (Jenkins Pipeline, Docker, окружения, скрипты, документация)
приближена к тому, как это устроено в реальных командах.

---

## 1. Что умеет приложение

REST API под префиксом `/api/v1`:

| Метод  | Путь                  | Назначение                          | Коды ответа     |
|--------|-----------------------|-------------------------------------|-----------------|
| GET    | `/health`             | Проверка живости сервиса            | 200             |
| GET    | `/api/v1/version`     | Версия и метаданные сборки          | 200             |
| GET    | `/api/v1/projects`    | Список проектов                     | 200             |
| GET    | `/api/v1/tasks`       | Список задач (фильтры `status`, `project_id`) | 200, 400 |
| POST   | `/api/v1/tasks`       | Создать задачу                      | 201, 400        |
| GET    | `/api/v1/tasks/<id>`  | Получить задачу                     | 200, 404        |
| PUT    | `/api/v1/tasks/<id>`  | Обновить задачу (частично)          | 200, 400, 404   |
| DELETE | `/api/v1/tasks/<id>`  | Удалить задачу                      | 200, 404        |

Поля задачи: `title` (обязательное, до 200 символов), `description` (до 2000),
`status` (`new`, `in_progress`, `review`, `done`, `cancelled`), `priority`
(`low`, `medium`, `high`, `critical`), `project_id` (ссылка на существующий проект),
`due_date` (`YYYY-MM-DD`). Все ошибки возвращаются в JSON — HTML-страниц у API нет.

Пример:

```bash
curl -X POST http://localhost:8123/api/v1/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "Настроить Jenkins Pipeline", "project_id": 1, "priority": "high"}'
```

```json
{
  "id": 1,
  "title": "Настроить Jenkins Pipeline",
  "description": "",
  "status": "new",
  "priority": "high",
  "project_id": 1,
  "due_date": null,
  "created_at": "2025-03-14T10:15:00+00:00",
  "updated_at": "2025-03-14T10:15:00+00:00"
}
```

---

## 2. Стек

- **Python 3.12**, **Flask 3.0.3** — веб-фреймворк;
- **gunicorn 22.0.0** — WSGI-сервер для production-образа;
- **pytest 8.2.2**, **pytest-cov 5.0.0** — тесты и покрытие;
- **flake8 7.0.0** — статический анализ кода;
- **Docker** + **docker compose** — упаковка и локальная имитация окружений;
- **Jenkins** (декларативный Pipeline) — основной инструмент CI/CD;
- **GitHub Actions** — альтернативный пайплайн для демонстрации эквивалентности.

---

## 3. Структура репозитория

```text
ПР4_CI_CD_TaskFlow/
├── app/
│   ├── __init__.py          # фабрика create_app(), /health, обработчики ошибок JSON
│   ├── api.py               # blueprint /api/v1, CRUD задач, валидация, in-memory хранилище
│   ├── main.py              # точка входа: app = create_app()
│   └── version.py           # VERSION = "1.4.0", BUILD_DATE/GIT_COMMIT из окружения
├── tests/
│   ├── conftest.py          # фикстуры app, client, sample_task
│   ├── test_api.py          # 16 модульных тестов API
│   └── test_smoke.py        # дымовые тесты развёрнутого окружения (skip без URL)
├── ci-scripts/
│   ├── build.sh             # сборка образа (аналог листинга из методички)
│   ├── deploy.sh            # деплой: staging | production
│   └── smoke-tests.sh       # curl /health и /api/v1/version с ретраями
├── deploy/
│   ├── staging/docker-compose.yml
│   └── production/docker-compose.yml
├── docs/
│   ├── JENKINS_SETUP.md     # пошаговая настройка Jenkins
│   ├── PIPELINE.md          # стадии, схемы, обработка ошибок, артефакты
│   └── RUNBOOK.md           # эксплуатация, откат, типовые инциденты
├── .github/workflows/ci.yml # альтернативный пайплайн GitHub Actions
├── Jenkinsfile              # декларативный Pipeline (усложнённый вариант)
├── Jenkinsfile.basic        # упрощённый Pipeline (базовый вариант)
├── Dockerfile               # python:3.12-slim, non-root, gunicorn, HEALTHCHECK
├── docker-compose.yml       # staging :8081 + production :8080
├── Makefile                 # install/test/lint/build/run/up-staging/up-prod/down
├── requirements.txt         # flask, gunicorn (точные версии)
├── requirements-dev.txt     # pytest, pytest-cov, flake8, requests
├── pytest.ini               # testpaths, pythonpath
├── .flake8                  # max-line-length = 120
├── .dockerignore
├── .gitignore
└── README.md
```

---

## 4. Локальный запуск

### 4.1 Виртуальное окружение и зависимости

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements-dev.txt
```

### 4.2 Запуск приложения

```bash
python -m app.main
```

По умолчанию сервис слушает `http://127.0.0.1:8000`. Порт и хост можно переопределить:

```bash
# PowerShell
$env:PORT = "8123"; $env:HOST = "127.0.0.1"; python -m app.main
# bash
PORT=8123 HOST=127.0.0.1 python -m app.main
```

Альтернатива через Flask CLI:

```bash
flask --app app.main run --host 127.0.0.1 --port 8123
```

Проверка:

```bash
curl http://127.0.0.1:8123/health
curl http://127.0.0.1:8123/api/v1/version
curl -X POST http://127.0.0.1:8123/api/v1/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "Проверка API", "project_id": 1}'
curl http://127.0.0.1:8123/api/v1/tasks/1
```

---

## 5. Тесты и линтер

```bash
pytest -q                                  # все модульные тесты
pytest -q --cov=app --cov-report=term-missing
flake8 app tests --max-line-length=120
```

Дымовые тесты для развёрнутого окружения (без переменной — будут пропущены):

```bash
# bash
SMOKE_TARGET_URL=http://localhost:8081 pytest -q tests/test_smoke.py
```

```powershell
# PowerShell
$env:SMOKE_TARGET_URL = "http://localhost:8081"
pytest -q tests/test_smoke.py
```

Те же цели доступны через `make`:

```bash
make install
make test
make lint
```

---

## 6. Сборка Docker-образа

```bash
docker build -t taskflow-api:local .
docker run --rm -p 8081:8000 taskflow-api:local
curl http://localhost:8081/health
```

Или через make/скрипт:

```bash
make build
./ci-scripts/build.sh 1.4.0
```

Особенности образа:

- базовый слой `python:3.12-slim`;
- зависимости ставятся отдельным слоем (кэш не инвалидируется при изменении кода);
- процесс работает от пользователя `appuser` (UID 1001), а не от root;
- `EXPOSE 8000`, `HEALTHCHECK` дергает `/health` внутри контейнера;
- точка входа — gunicorn с 2 воркерами.

---

## 7. Локальная имитация окружений

В репозитории два compose-файла и общий `docker-compose.yml`:

| Окружение  | Файл                                  | Порт хоста | Внутренний порт |
|------------|---------------------------------------|-----------|-----------------|
| staging    | `deploy/staging/docker-compose.yml`    | 8081      | 8000            |
| production | `deploy/production/docker-compose.yml` | 8080      | 8000            |

```bash
make up-staging      # http://localhost:8081
make up-prod         # http://localhost:8080
./ci-scripts/deploy.sh staging
./ci-scripts/smoke-tests.sh http://localhost:8081
make down
```

Переменная `IMAGE_TAG` позволяет развернуть конкретную версию образа:

```bash
IMAGE_TAG=1.4.0 docker compose -f deploy/production/docker-compose.yml up -d
```

---

## 8. Подключение репозитория к Jenkins

Краткая последовательность (подробно — в [docs/JENKINS_SETUP.md](docs/JENKINS_SETUP.md)):

1. Установить Jenkins (например, контейнером) и плагины: Pipeline, Git,
   Docker Pipeline, JUnit, Blue Ocean, Credentials Binding, Email Extension.
2. Добавить credentials:
   - `docker-registry` (Username with password) — для `docker login`/`docker push`;
   - `github-token` (Secret text) — для доступа к GitHub и webhook.
3. Подготовить агента с меткой `docker` (на нём установлены docker и docker compose).
4. Создать Pipeline job: **New Item → Pipeline → Pipeline script from SCM →
   Git → URL репозитория → Script Path = `Jenkinsfile`**.
5. Включить параметризованную сборку — параметры берутся из блока `parameters`
   (`BRANCH`, `IMAGE_TAG`, `PUBLISH_IMAGE`, `REGISTRY`).
6. Настроить webhook GitHub: `http://<jenkins>/github-webhook/`, событие `push`.
7. Запустить сборку: `Build with Parameters`.

Базовый вариант пайплайна — `Jenkinsfile.basic` (checkout → сборка → тесты → деплой).
Усложнённый — `Jenkinsfile`.

---

## 9. Структура пайплайна (Jenkinsfile)

| Стадия                      | Что делает                                                        |
|-----------------------------|-------------------------------------------------------------------|
| Checkout                    | `checkout scm`, вывод последнего коммита, вычисление версии/тега   |
| Build image                 | `docker build` с тегами `<образ>:<тег>` и `<registry>/<образ>:<тег>` |
| Lint                        | `flake8 app tests --max-line-length=120` внутри контейнера         |
| Unit tests                  | `pytest` + JUnit XML + покрытие внутри контейнера                  |
| Публикация образа           | `docker login` + `docker push` (только при `PUBLISH_IMAGE=true`)   |
| Deploy staging              | `docker compose up -d` для staging (порт 8081)                     |
| Smoke test staging          | `curl --retry` по `/health` и `/api/v1/version`                    |
| Приёмочные тесты staging    | сценарий CRUD через API staging                                    |
| Ручное подтверждение        | `input` с кнопкой `Approve` (таймаут 15 минут)                     |
| Deploy production           | `docker compose up -d` для production (порт 8080)                  |
| Smoke test production       | `curl --retry` по `/health` и `/api/v1/version`                    |
| Очистка                     | остановка compose-окружений (выполняется всегда)                   |

После стадий в `post`:

- `always` — публикация JUnit-отчёта, архивация `reports/**`, `docker system prune -f`;
- `success` / `failure` / `unstable` — сообщения в лог сборки;
- `cleanup` — удаление рабочей директории.

Схема и обработка ошибок — в [docs/PIPELINE.md](docs/PIPELINE.md).

---

## 10. GitHub Actions

Файл `.github/workflows/ci.yml` повторяет основные шаги Jenkins:

- job `lint-and-test`: установка Python 3.12, flake8, pytest с JUnit и coverage,
  выгрузка артефактов;
- job `docker-build`: сборка образа, запуск контейнера, smoke-проверка
  `/health` и `/api/v1/version`, логи при ошибке.

Это показывает, что пайплайн — свойство процесса, а не конкретного инструмента.

---

## 11. Ограничения учебного проекта

- Хранилище задач находится в памяти процесса: данные теряются при рестарте,
  а несколько реплик не разделяют состояние.
- Нет аутентификации и авторизации — API открыт, как и положено лабораторному стенду.
- Нет постоянной БД, миграций и настоящих интеграционных тестов с внешними системами.
- Публикация образа требует настроенного registry; по умолчанию `PUBLISH_IMAGE=false`.
- Скрипты `ci-scripts/*.sh` рассчитаны на Linux-агент Jenkins (bash + curl + docker).
