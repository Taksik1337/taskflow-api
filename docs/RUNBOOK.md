# RUNBOOK: эксплуатация TaskFlow API

Документ для дежурного инженера: как развернуть, проверить, откатить и что делать
при типовых инцидентах. Все команды выполняются из корня репозитория
`ПР4_CI_CD_TaskFlow` на машине с Docker и docker compose.

---

## 1. Окружения

| Окружение | URL | Compose-файл | Контейнер | Образ |
|-----------|-----|--------------|-----------|-------|
| staging | <http://localhost:8081> | `deploy/staging/docker-compose.yml` | `taskflow-staging` | `taskflow-api:${IMAGE_TAG:-staging}` |
| production | <http://localhost:8080> | `deploy/production/docker-compose.yml` | `taskflow-production` | `taskflow-api:${IMAGE_TAG:-production}` |

Данные хранятся **в памяти контейнера**: при пересоздании контейнера задачи
теряются. Для staging это нормально; для production в реальной системе нужна БД.

---

## 2. Проверка здоровья

```bash
# Через API
curl -fsS http://localhost:8081/health
curl -fsS http://localhost:8081/api/v1/version

# Через healthcheck Docker
docker inspect --format '{{.State.Health.Status}}' taskflow-staging
docker inspect --format '{{.State.Health.Status}}' taskflow-production

# Через скрипт с ретраями
./ci-scripts/smoke-tests.sh http://localhost:8081
./ci-scripts/smoke-tests.sh http://localhost:8080
```

Ожидаемые ответы:

```json
{"status": "ok", "service": "taskflow-api", "version": "1.4.0", ...}
{"service": "taskflow-api", "version": "1.4.0", "build_date": "...", "commit": "..."}
```

`build_date` и `commit` позволяют понять, какая именно сборка сейчас работает.

---

## 3. Деплой

### 3.1. Staging

```bash
# из Jenkins (стадия Deploy staging) или вручную:
IMAGE_TAG=staging docker compose -f deploy/staging/docker-compose.yml up -d --force-recreate

# либо скриптом:
./ci-scripts/deploy.sh staging
```

### 3.2. Production

Production обновляется только после ручного подтверждения в Jenkins.
Вручную (аварийный случай, с согласованием):

```bash
# 1. Убедиться, что образ уже собран и протестирован
docker image ls taskflow-api

# 2. Задеплоить конкретную версию
IMAGE_TAG=1.4.0 docker compose -f deploy/production/docker-compose.yml up -d --force-recreate

# 3. Проверить
./ci-scripts/smoke-tests.sh http://localhost:8080
```

### 3.3. Проверка перед деплоем

- [ ] CI-сборка зелёная (Lint, Unit tests);
- [ ] staging проверен и отвечает;
- [ ] `PUBLISH_IMAGE`/тег образа соответствуют релизу;
- [ ] есть согласование на изменение production.

---

## 4. Откат (rollback)

Откат = запуск предыдущего тега образа. Образы с тегами версий должны
оставаться в registry/на агенте.

```bash
# 1. Посмотреть доступные теги
docker image ls taskflow-api --format '{{.Repository}}:{{.Tag}} {{.CreatedAt}}'

# 2. Откатить production на предыдущую версию (пример: 1.3.1)
IMAGE_TAG=1.3.1 docker compose -f deploy/production/docker-compose.yml up -d --force-recreate

# 3. Проверить версию и здоровье
curl -fsS http://localhost:8080/api/v1/version
curl -fsS http://localhost:8080/health
```

Если используется registry:

```bash
docker pull registry.example.com/taskflow:1.3.1
IMAGE_TAG=1.3.1 docker compose -f deploy/production/docker-compose.yml up -d --no-build
```

Целевое время отката — до 5 минут. Если откат не помог, эскалировать
владельцу сервиса и зафиксировать инцидент.

---

## 5. Логи и диагностика

```bash
# Логи контейнера (последние 100 строк)
docker logs --tail=100 -f taskflow-production

# Состояние и здоровье
docker ps --filter name=taskflow
docker inspect --format '{{json .State.Health}}' taskflow-staging

# Compose-статус
docker compose -f deploy/production/docker-compose.yml ps

# Внутренние логи gunicorn пишутся в stdout контейнера (access/error log = "-")
```

Полезные проверки внутри контейнера:

```bash
docker exec -it taskflow-production sh -c 'curl -fsS http://127.0.0.1:8000/health'
docker exec -it taskflow-production id          # должен быть appuser (UID 1001)
```

---

## 6. Типовые инциденты

| Симптом | Вероятная причина | Действия |
|---------|-------------------|----------|
| `/health` не отвечает, контейнер `restarting` | ошибка старта gunicorn, занят порт | `docker logs taskflow-production`; проверить `docker ps -a`, освободить порт |
| `docker compose up` падает: `port is already allocated` | старый контейнер или другой сервис на 8080/8081 | `docker compose ... down --remove-orphans`; `netstat -ano \| findstr :8080` |
| Контейнер `unhealthy` | не проходит HEALTHCHECK (`/health` != 200) | проверить логи, `docker exec ... curl /health`, пересобрать образ |
| `502`/обрыв соединения | приложение упало или таймаут gunicorn | логи, увеличить `--timeout` при долгих запросах |
| Задачи «пропали» после деплоя | in-memory хранилище, контейнер пересоздан | ожидаемо; для сохранности нужна БД (вне рамок ПР4) |
| Медленные ответы | 2 воркера gunicorn, нагрузка | увеличить `--workers`/`--threads`, проверить CPU |
| `docker build` падает на pip install | нет сети/registry, неверные версии | проверить `requirements.txt`, прокси, `docker build --no-cache` |
| Jenkins: `No agent found with label docker` | агент offline / нет метки | см. [JENKINS_SETUP.md](JENKINS_SETUP.md), раздел 5 |
| Jenkins: публикация образа падает | неверный registry/credentials | проверить `REGISTRY`, `docker-registry`; при необходимости `PUBLISH_IMAGE=false` |

---

## 7. Плановые работы

1. Согласовать окно (для production — минимум за сутки).
2. Собрать и проверить образ на staging.
3. Выключить/приостановить задания Jenkins на время окна
   (если они могут деплоить конкурентно).
4. Задеплоить, проверить `/health` и `/api/v1/version`, выполнить
   базовый CRUD-сценарий.
5. Сообщить о завершении; при проблемах — откат (раздел 4).

---

## 8. Остановка окружений

```bash
# Остановить и удалить контейнеры (данные в памяти будут потеряны)
docker compose -f deploy/staging/docker-compose.yml down --remove-orphans
docker compose -f deploy/production/docker-compose.yml down --remove-orphans

# либо
make down
```

---

## 9. Эскалация

| Уровень | Кто | Когда |
|---------|-----|-------|
| L1 | дежурный инженер | первый контакт, проверка `/health`, логи, откат |
| L2 | владелец сервиса (Team Platform) | ошибки приложения, деградация, нужен фикс кода |
| L3 | инфраструктура / DevOps | проблемы Docker, registry, Jenkins, сеть |

При инциденте фиксировать: время, версию (`/api/v1/version`), действия,
результат. Это основа для post-mortem.
