"""Модульные тесты REST API TaskFlow (16 тестов).

Запуск: pytest -q
С отчётом для Jenkins: pytest --junitxml=reports/junit.xml --cov=app
"""


def test_health_returns_ok(client):
    """GET /health отдаёт 200 и статус ok."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "ok"
    assert data["service"] == "taskflow-api"


def test_version_returns_metadata(client):
    """GET /api/v1/version отдаёт версию 1.4.0 и метаданные сборки."""
    response = client.get("/api/v1/version")
    assert response.status_code == 200
    data = response.get_json()
    assert data["version"] == "1.4.0"
    assert "build_date" in data
    assert "commit" in data


def test_projects_list(client):
    """GET /api/v1/projects возвращает непустой список проектов."""
    response = client.get("/api/v1/projects")
    assert response.status_code == 200
    projects = response.get_json()
    assert isinstance(projects, list)
    assert len(projects) == 3
    assert {project["key"] for project in projects} == {"TF", "MOB", "INT"}


def test_tasks_list_empty(client):
    """В новом приложении список задач пуст."""
    response = client.get("/api/v1/tasks")
    assert response.status_code == 200
    assert response.get_json() == []


def test_create_task(client):
    """POST /api/v1/tasks создаёт задачу и возвращает 201."""
    response = client.post(
        "/api/v1/tasks",
        json={"title": "  Написать Dockerfile  ", "project_id": 2},
    )
    assert response.status_code == 201
    task = response.get_json()
    assert task["id"] == 1
    assert task["title"] == "Написать Dockerfile"  # пробелы обрезаны
    assert task["status"] == "new"
    assert task["priority"] == "medium"
    assert task["project_id"] == 2
    assert task["created_at"]


def test_create_task_without_title_returns_400(client):
    """Отсутствие обязательного поля title — ошибка 400."""
    response = client.post("/api/v1/tasks", json={"description": "Без заголовка"})
    assert response.status_code == 400
    data = response.get_json()
    assert data["error"] == "validation_error"
    assert "title" in data["details"]


def test_create_task_blank_title_returns_400(client):
    """Заголовок из пробелов считается пустым."""
    response = client.post("/api/v1/tasks", json={"title": "   "})
    assert response.status_code == 400
    assert "title" in response.get_json()["details"]


def test_create_task_invalid_status_returns_400(client):
    """Недопустимый статус — ошибка валидации."""
    response = client.post("/api/v1/tasks", json={"title": "Задача", "status": "flying"})
    assert response.status_code == 400
    assert "status" in response.get_json()["details"]


def test_create_task_unknown_project_returns_400(client):
    """Ссылка на несуществующий проект — ошибка 400."""
    response = client.post("/api/v1/tasks", json={"title": "Задача", "project_id": 999})
    assert response.status_code == 400
    assert "project_id" in response.get_json()["details"]


def test_get_task_by_id(client, sample_task):
    """GET /api/v1/tasks/<id> возвращает созданную задачу."""
    response = client.get(f"/api/v1/tasks/{sample_task['id']}")
    assert response.status_code == 200
    data = response.get_json()
    assert data["id"] == sample_task["id"]
    assert data["title"] == "Настроить пайплайн"


def test_get_missing_task_returns_404(client):
    """Чтение несуществующей задачи — 404 и JSON-ошибка."""
    response = client.get("/api/v1/tasks/404")
    assert response.status_code == 404
    data = response.get_json()
    assert data["error"] == "task_not_found"


def test_update_task(client, sample_task):
    """PUT /api/v1/tasks/<id> обновляет переданные поля."""
    response = client.put(
        f"/api/v1/tasks/{sample_task['id']}",
        json={"status": "done", "priority": "critical"},
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "done"
    assert data["priority"] == "critical"
    assert data["title"] == sample_task["title"]  # не переданные поля не меняются


def test_update_missing_task_returns_404(client):
    """Обновление несуществующей задачи — 404."""
    response = client.put("/api/v1/tasks/100500", json={"status": "done"})
    assert response.status_code == 404
    assert response.get_json()["error"] == "task_not_found"


def test_delete_task(client, sample_task):
    """DELETE удаляет задачу, повторное удаление даёт 404."""
    response = client.delete(f"/api/v1/tasks/{sample_task['id']}")
    assert response.status_code == 200
    assert response.get_json()["deleted"] == sample_task["id"]
    assert client.get(f"/api/v1/tasks/{sample_task['id']}").status_code == 404


def test_delete_missing_task_returns_404(client):
    """Удаление несуществующей задачи — 404."""
    response = client.delete("/api/v1/tasks/777")
    assert response.status_code == 404
    assert response.get_json()["error"] == "task_not_found"


def test_filter_tasks_by_status(client):
    """Фильтр ?status= возвращает только подходящие задачи."""
    client.post("/api/v1/tasks", json={"title": "Новая задача", "status": "new"})
    client.post("/api/v1/tasks", json={"title": "Готовая задача", "status": "done"})

    response = client.get("/api/v1/tasks?status=done")
    assert response.status_code == 200
    tasks = response.get_json()
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Готовая задача"

    invalid = client.get("/api/v1/tasks?status=unknown")
    assert invalid.status_code == 400
