#!/usr/bin/env bash
# Деплой TaskFlow API в выбранное окружение.
# Использование: ./ci-scripts/deploy.sh staging|production
# Скрипт использует docker compose из deploy/<окружение>/docker-compose.yml.

set -euo pipefail

ENVIRONMENT="${1:-}"
IMAGE_TAG="${IMAGE_TAG:-latest}"

case "${ENVIRONMENT}" in
  staging)
    COMPOSE_FILE="deploy/staging/docker-compose.yml"
    APP_URL="http://localhost:8081"
    ;;
  production)
    COMPOSE_FILE="deploy/production/docker-compose.yml"
    APP_URL="http://localhost:8080"
    ;;
  *)
    echo "Ошибка: укажите окружение — staging или production" >&2
    echo "Пример: $0 staging" >&2
    exit 2
    ;;
esac

echo "==> Деплой TaskFlow API в окружение '${ENVIRONMENT}'"
echo "    Compose-файл: ${COMPOSE_FILE}"
echo "    Тег образа:   ${IMAGE_TAG}"

export IMAGE_TAG
docker compose -f "${COMPOSE_FILE}" pull || echo "    (образ собран локально — pull пропущен)"
docker compose -f "${COMPOSE_FILE}" up -d --force-recreate

echo "==> Ожидание готовности ${APP_URL}/health (до 60 с)"
for attempt in $(seq 1 30); do
  if curl -fsS "${APP_URL}/health" > /dev/null 2>&1; then
    echo "==> Окружение '${ENVIRONMENT}' готово: ${APP_URL}"
    curl -fsS "${APP_URL}/api/v1/version"
    echo
    exit 0
  fi
  sleep 2
done

echo "Ошибка: сервис не поднялся за 60 секунд" >&2
docker compose -f "${COMPOSE_FILE}" ps >&2
docker compose -f "${COMPOSE_FILE}" logs --tail=50 >&2
exit 1

