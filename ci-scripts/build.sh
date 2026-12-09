#!/usr/bin/env bash
# Сборка Docker-образа TaskFlow API (аналог листинга из методички).
# Использование: ./ci-scripts/build.sh [ТЕГ]
# По умолчанию тег — taskflow-api:local. Переменные IMAGE_NAME/IMAGE_TAG
# можно переопределить через окружение (так делает Jenkinsfile).

set -euo pipefail

IMAGE_NAME="${IMAGE_NAME:-taskflow-api}"
IMAGE_TAG="${1:-${IMAGE_TAG:-local}}"
BUILD_DATE="${BUILD_DATE:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}"
GIT_COMMIT="${GIT_COMMIT:-$(git rev-parse --short HEAD 2>/dev/null || echo unknown)}"

echo "==> Сборка образа ${IMAGE_NAME}:${IMAGE_TAG}"
echo "    BUILD_DATE=${BUILD_DATE}"
echo "    GIT_COMMIT=${GIT_COMMIT}"

docker build \
  --build-arg BUILD_DATE="${BUILD_DATE}" \
  --build-arg GIT_COMMIT="${GIT_COMMIT}" \
  -t "${IMAGE_NAME}:${IMAGE_TAG}" \
  -f Dockerfile .

echo "==> Образ ${IMAGE_NAME}:${IMAGE_TAG} успешно собран"
docker images "${IMAGE_NAME}" --format 'table {{.Repository}}\t{{.Tag}}\t{{.Size}}\t{{.CreatedAt}}'

