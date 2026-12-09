# Пайплайн TaskFlow API: стадии, схемы, обработка ошибок

Документ описывает `Jenkinsfile` (усложнённый вариант ПР4). Базовый вариант
`Jenkinsfile.basic` содержит только четыре стадии: Checkout → Сборка → Тесты → Деплой.

---

## 1. Общая схема

```mermaid
flowchart TD
    A[Push в GitHub] --> B[Webhook / Poll SCM]
    B --> C[Jenkins: Pipeline job]
    C --> D[Checkout]
    D --> E[Build image]
    E --> F[Lint: flake8]
    F --> G[Unit tests: pytest + coverage]
    G --> H{PUBLISH_IMAGE?}
    H -- да --> I[docker login + push]
    H -- нет --> J[Deploy staging]
    I --> J
    J --> K[Smoke test staging: /health, /version]
    K --> L[Приёмочные тесты staging: CRUD]
    L --> M{Ручное подтверждение Approve}
    M -- отклонено/таймаут --> N[Остановка: production не меняется]
    M -- Approve --> O[Deploy production]
    O --> P[Smoke test production]
    P --> Q[Очистка: compose down]
    Q --> R[post: junit, artifacts, prune]
```

Ключевая идея: **production меняется только после явного подтверждения
человеком**, а до этого та же сборка уже проверена на staging.

---

## 2. Стадии

| № | Стадия | Инструменты | Результат / критерий успеха |
|---|--------|-------------|------------------------------|
| 1 | Checkout | `checkout scm`, `git log -1` | код получен, вычислены `GIT_COMMIT`, `BUILD_DATE`, `APP_VERSION` |
| 2 | Build image | `docker build` | образ `<IMAGE_NAME>:<тег>` и `<REGISTRY>/taskflow-api:<тег>` |
| 3 | Lint | `flake8` в контейнере | 0 замечаний при `--max-line-length=120` |
| 4 | Unit tests | `pytest`, `pytest-cov` | все тесты зелёные, создан `reports/junit.xml` и `reports/coverage.xml` |
| 5 | Публикация образа | `withCredentials`, `docker login`, `docker push` | только при `PUBLISH_IMAGE=true`; образ в registry |
| 6 | Deploy staging | `docker compose up -d` | контейнер `taskflow-staging` слушает 8081 |
| 7 | Smoke test staging | `curl --retry` | `/health` и `/api/v1/version` отвечают 200 |
| 8 | Приёмочные тесты staging | Python + `urllib` в контейнере | health + create/read/update/delete задачи |
| 9 | Ручное подтверждение | `input` | нажата кнопка `Approve` (таймаут 15 минут) |
| 10 | Deploy production | `docker compose up -d` | контейнер `taskflow-production` слушает 8080 |
| 11 | Smoke test production | `curl --retry` | `/health` и `/api/v1/version` отвечают 200 |
| 12 | Очистка | `docker compose down` | окружения остановлены, ресурсы освобождены |

Дополнительно в блоке `options`:

- `timestamps()` — время у каждой строки лога;
- `buildDiscarder(logRotator(numToKeepStr: '10', artifactNumToKeepStr: '5'))` —
  хранить 10 сборок и 5 наборов артефактов;
- `timeout(time: 30, unit: 'MINUTES')` — общий лимит сборки;
- `disableConcurrentBuilds()` — нельзя параллельно деплоить одну и ту же ветку;
- `ansiColor('xterm')` — цветной лог.

---

## 3. Последовательность вызовов (sequence)

```mermaid
sequenceDiagram
    autonumber
    participant Dev as Разработчик
    participant GH as GitHub
    participant J as Jenkins (агент docker)
    participant Reg as Docker Registry
    participant S as Staging :8081
    participant P as Production :8080

    Dev->>GH: git push origin main
    GH->>J: webhook /github-webhook/
    J->>J: checkout scm, git log -1
    J->>J: docker build (тег + registry-тег)
    J->>J: flake8 + pytest (в контейнере)
    alt PUBLISH_IMAGE = true
        J->>Reg: docker login + docker push
    end
    J->>S: docker compose up -d
    J->>S: curl /health, /api/v1/version (retry)
    J->>S: приёмочный CRUD-сценарий
    J->>Dev: input «Approve»
    Dev-->>J: Approve
    J->>P: docker compose up -d
    J->>P: curl /health, /api/v1/version (retry)
    J->>S: docker compose down
    J->>P: docker compose down
```

---

## 4. Обработка ошибок

### 4.1. Принцип fail fast

Каждая стадия выполняется только при успехе предыдущей: если упал линтер,
образ не публикуется и staging не обновляется. Это дешевле, чем откатывать
сломанный деплой.

### 4.2. Ретраи в smoke-тестах

```groovy
curl --fail --silent --show-error \
     --retry 10 --retry-delay 3 --retry-connrefused \
     ${STAGING_URL}/health
```

- `--retry 10` — до 10 повторов;
- `--retry-delay 3` — пауза 3 секунды;
- `--retry-connrefused` — повторять, даже если порт ещё не открыт
  (контейнер только стартует).

Без ретраев smoke-тест падал бы на гонке «контейнер ещё поднимается».

### 4.3. Таймауты

| Где | Значение | Что защищает |
|-----|----------|--------------|
| `options.timeout` | 30 минут | зависшую сборку целиком |
| `timeout` вокруг `input` | 15 минут | вечно ждущее ручное подтверждение |
| `gunicorn --timeout` | 30 секунд | зависшие воркеры приложения |

### 4.4. Обязательная очистка

Стадия `Очистка` объявлена с `when { always() }`, поэтому выполняется даже при
падении предыдущих стадий. В `post { always { ... } }` дополнительно вызывается
`docker system prune -f`, чтобы не копить слои и остановленные контейнеры.

### 4.5. Ошибки в `post`

`junit` и `archiveArtifacts` вызываются с `allowEmptyResults` /
`allowEmptyArchive`: если тесты не успели создать отчёт, сборка не должна
падать из-за отсутствия файла — причина уже видна в логе стадии.

### 4.6. Отклонение ручного подтверждения

Если нажать **Abort** в окне `input`, стадия и сборка завершаются со статусом
`ABORTED`; production не затрагивается. Staging остаётся поднятым для разбора —
это осознанно: разработчик может проверить окружение вручную, а `Очистка`
всё равно остановит контейнеры после завершения пайплайна.

---

## 5. Артефакты

| Артефакт | Путь | Кто использует |
|----------|------|----------------|
| JUnit-отчёт | `reports/junit.xml` | Jenkins UI (Trend, Blue Ocean), `junit` step |
| Покрытие (Cobertura/XML) | `reports/coverage.xml` | отчёты покрытия, codecov |
| Лог покрытия | stdout стадии Unit tests | быстрый просмотр в консоли |
| Docker-образ | `<registry>/taskflow-api:<тег>` | деплой staging/production |

Просмотр: страница сборки → **Artifacts** / **Test Result** / **Coverage Report**.

---

## 6. Уведомления

В `post` реализованы сообщения в лог:

- `success` — версия и коммит, развёрнутые в staging/production;
- `failure` — указание смотреть `reports/` и лог стадии;
- `unstable` — часть проверок с предупреждениями;
- `always` — итоговый статус `currentBuild.currentResult`.

Для реальных уведомлений подключается Email Extension (см.
[JENKINS_SETUP.md](JENKINS_SETUP.md), раздел 9) или Slack-плагин.

---

## 7. Ветвление и окружения

| Ветка | Параметры | Куда деплоит |
|-------|-----------|--------------|
| `develop` | `IMAGE_TAG=staging`, `PUBLISH_IMAGE=true` | staging |
| `release/1.4` | `IMAGE_TAG=1.4.0` | staging → production после Approve |
| `main` | `IMAGE_TAG=latest` | staging → production после Approve |

Фактическая ветка определяется настройкой job **Branch Specifier**, потому что
стадия Checkout использует `checkout scm`. Параметр `BRANCH` — информационный
(попадает в описание сборки) и помогает выбрать параметры запуска вручную.

Рекомендуемая практика: ограничить деплой в production через
`when { branch 'main' }`, если нужно запретить выпуск из feature-веток.

---

## 8. Переменные окружения пайплайна

| Переменная | Значение | Где используется |
|------------|----------|------------------|
| `APP_NAME` | `taskflow-api` | логи, имена ресурсов |
| `IMAGE_NAME` | `taskflow-api` | теги образов |
| `REGISTRY_CREDENTIALS_ID` | `docker-registry` | `withCredentials` |
| `STAGING_URL` | `http://localhost:8081` | smoke/приёмочные тесты |
| `PROD_URL` | `http://localhost:8080` | smoke-тесты production |
| `GIT_COMMIT` | короткий SHA | `--build-arg`, `/api/v1/version` |
| `BUILD_DATE` | ISO 8601 UTC | `--build-arg`, `/api/v1/version` |
| `APP_VERSION` | `1.4.0` из `app/version.py` | описание сборки |
| `FULL_IMAGE` | `<REGISTRY>/taskflow-api:<тег>` | публикация образа |
