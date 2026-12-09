"""Дымовые тесты для развёрнутых окружений (staging / production).

Проверяют, что сервис поднялся и отвечает на /health и /api/v1/version.
Адрес берётся из переменной окружения SMOKE_TARGET_URL (приоритет),
либо STAGING_URL / PROD_URL. Если ни одна переменная не задана, тесты
пропускаются (skip) — в юнит-прогоне без окружения это нормально.

Пример запуска:
    SMOKE_TARGET_URL=http://localhost:8081 pytest -q tests/test_smoke.py
"""

import os

import pytest
import requests

TIMEOUT_SECONDS = 10


def _target_url() -> str | None:
    """Определить базовый URL проверяемого окружения."""
    for variable in ("SMOKE_TARGET_URL", "STAGING_URL", "PROD_URL"):
        value = os.environ.get(variable)
        if value:
            return value.rstrip("/")
    return None


@pytest.fixture(scope="module")
def base_url() -> str:
    """Базовый URL окружения или skip, если он не сконфигурирован."""
    url = _target_url()
    if not url:
        pytest.skip("Не задан SMOKE_TARGET_URL/STAGING_URL/PROD_URL — дымовые тесты пропущены")
    return url


def test_health_endpoint(base_url):
    """Эндпоинт /health отвечает 200 и status=ok."""
    response = requests.get(f"{base_url}/health", timeout=TIMEOUT_SECONDS)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "ok"


def test_version_endpoint(base_url):
    """Эндпоинт /api/v1/version отвечает 200 и содержит версию."""
    response = requests.get(f"{base_url}/api/v1/version", timeout=TIMEOUT_SECONDS)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["version"]
    assert payload["service"] == "taskflow-api"
