"""Общие фикстуры pytest для тестов TaskFlow API."""

import pytest

from app import create_app


@pytest.fixture()
def app():
    """Новый экземпляр приложения на каждый тест (изолированное хранилище)."""
    application = create_app({"TESTING": True})
    yield application


@pytest.fixture()
def client(app):
    """Тестовый HTTP-клиент Flask."""
    return app.test_client()


@pytest.fixture()
def sample_task(client):
    """Заранее созданная задача — используется в тестах чтения/обновления."""
    response = client.post(
        "/api/v1/tasks",
        json={
            "title": "Настроить пайплайн",
            "description": "Декларативный Jenkins Pipeline для TaskFlow API",
            "status": "in_progress",
            "priority": "high",
            "project_id": 1,
            "due_date": "2025-12-31",
        },
    )
    assert response.status_code == 201, response.get_data(as_text=True)
    return response.get_json()
