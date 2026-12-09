#!/usr/bin/env bash
# Дымчатый тест развёрнутого окружения: /health и /api/v1/version должны
# отвечать HTTP 200. Использование: ./ci-scripts/smoke-tests.sh <URL>
# Пример: ./ci-scripts/smoke-tests.sh http://localhost:8081

set -euo pipefail

BASE_URL="${1:-${SMOKE_TARGET_URL:-http://localhost:8081}}"
MAX_RETRIES="${MAX_RETRIES:-10}"
RETRY_DELAY="${RETRY_DELAY:-3}"

echo "==> Дымовые тесты для ${BASE_URL}"

check_endpoint() {
  local path="$1"
  local url="${BASE_URL}${path}"
  local code

  for attempt in $(seq 1 "${MAX_RETRIES}"); do
    code="$(curl -s -o /tmp/smoke_body.json -w '%{http_code}' --max-time 5 "${url}" || true)"
    if [ "${code}" = "200" ]; then
      echo "    [OK]  ${path} -> HTTP ${code}"
      return 0
    fi
    echo "    [..]  ${path} -> HTTP ${code} (попытка ${attempt}/${MAX_RETRIES})"
    sleep "${RETRY_DELAY}"
  done

  echo "    [FAIL] ${path} не вернул 200 за ${MAX_RETRIES} попыток" >&2
  echo "    Тело ответа:" >&2
  cat /tmp/smoke_body.json >&2 || true
  return 1
}

check_endpoint "/health"
check_endpoint "/api/v1/version"

echo "==> Дымовые тесты пройдены"

