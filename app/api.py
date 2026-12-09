"""REST API TaskFlow: проекты и задачи.

Все эндпоинты расположены под префиксом /api/v1. Хранилище — in-memory
(словарь в памяти процесса), доступ к нему защищён блокировкой RLock,
поскольку gunicorn обрабатывает запросы в нескольких потоках.

Реализованы коды ответов: 200 (успех), 201 (создано), 400 (ошибка
валидации), 404 (объект не найден).
"""

import threading
from datetime import date, datetime, timezone

from flask import Blueprint, current_app, jsonify, request

from app.version import version_info

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

# Допустимые значения перечисляемых полей задачи.
ALLOWED_STATUSES = ("new", "in_progress", "review", "done", "cancelled")
ALLOWED_PRIORITIES = ("low", "medium", "high", "critical")

# Ограничения на длину текстовых полей.
MAX_TITLE_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 2000

# Демонстрационный справочник проектов. В реальной системе он хранился бы
# в базе данных, здесь — статический список для простоты лабораторной работы.
DEFAULT_PROJECTS = (
    {"id": 1, "key": "TF", "name": "TaskFlow Core", "owner": "team-platform"},
    {"id": 2, "key": "MOB", "name": "TaskFlow Mobile", "owner": "team-mobile"},
    {"id": 3, "key": "INT", "name": "Integrations", "owner": "team-integrations"},
)


class ValidationError(Exception):
    """Ошибка валидации входных данных (преобразуется в HTTP 400)."""

    def __init__(self, details: dict):
        super().__init__("Ошибка валидации данных")
        self.details = details


class TaskStore:
    """Потокобезопасное in-memory хранилище задач."""

    def __init__(self, projects=None):
        self._lock = threading.RLock()
        self._tasks: dict[int, dict] = {}
        self._next_id = 1
        self._projects = list(projects or DEFAULT_PROJECTS)

    # --- проекты -----------------------------------------------------
    def list_projects(self) -> list[dict]:
        with self._lock:
            return [dict(project) for project in self._projects]

    def project_exists(self, project_id: int) -> bool:
        with self._lock:
            return any(project["id"] == project_id for project in self._projects)

    # --- задачи ------------------------------------------------------
    def list_tasks(self, status=None, project_id=None) -> list[dict]:
        with self._lock:
            tasks = [dict(task) for task in self._tasks.values()]
        if status is not None:
            tasks = [task for task in tasks if task["status"] == status]
        if project_id is not None:
            tasks = [task for task in tasks if task["project_id"] == project_id]
        return sorted(tasks, key=lambda task: task["id"])

    def get_task(self, task_id: int) -> dict | None:
        with self._lock:
            task = self._tasks.get(task_id)
            return dict(task) if task else None

    def create_task(self, payload: dict) -> dict:
        with self._lock:
            task = {
                "id": self._next_id,
                "title": payload["title"],
                "description": payload.get("description", ""),
                "status": payload.get("status", "new"),
                "priority": payload.get("priority", "medium"),
                "project_id": payload.get("project_id"),
                "due_date": payload.get("due_date"),
                "created_at": _utc_now(),
                "updated_at": _utc_now(),
            }
            self._tasks[task["id"]] = task
            self._next_id += 1
            return dict(task)

    def update_task(self, task_id: int, payload: dict) -> dict | None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None
            for field in ("title", "description", "status", "priority", "project_id", "due_date"):
                if field in payload:
                    task[field] = payload[field]
            task["updated_at"] = _utc_now()
            return dict(task)

    def delete_task(self, task_id: int) -> bool:
        with self._lock:
            if task_id not in self._tasks:
                return False
            del self._tasks[task_id]
            return True

    def count(self) -> int:
        with self._lock:
            return len(self._tasks)


def _utc_now() -> str:
    """Текущее время в формате ISO 8601 (UTC)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_store() -> TaskStore:
    """Получить хранилище, привязанное к текущему приложению."""
    return current_app.extensions["task_store"]


# ---------------------------------------------------------------------------
# Валидация
# ---------------------------------------------------------------------------
def _validate_task_payload(payload, partial=False) -> dict:
    """Проверить тело запроса и вернуть очищенные данные.

    partial=True используется для PUT: разрешено передавать часть полей,
    но переданные поля всё равно валидируются.
    """
    if not isinstance(payload, dict):
        raise ValidationError({"body": "Тело запроса должно быть JSON-объектом"})

    errors: dict[str, str] = {}
    cleaned: dict = {}

    if "title" not in payload and not partial:
        errors["title"] = "Поле 'title' обязательно"
    elif "title" in payload:
        title = payload["title"]
        if not isinstance(title, str) or not title.strip():
            errors["title"] = "Поле 'title' должно быть непустой строкой"
        elif len(title.strip()) > MAX_TITLE_LENGTH:
            errors["title"] = f"Длина 'title' не должна превышать {MAX_TITLE_LENGTH} символов"
        else:
            cleaned["title"] = title.strip()

    if "description" in payload:
        description = payload["description"]
        if not isinstance(description, str):
            errors["description"] = "Поле 'description' должно быть строкой"
        elif len(description) > MAX_DESCRIPTION_LENGTH:
            errors["description"] = (
                f"Длина 'description' не должна превышать {MAX_DESCRIPTION_LENGTH} символов"
            )
        else:
            cleaned["description"] = description

    if "status" in payload:
        status = payload["status"]
        if status not in ALLOWED_STATUSES:
            errors["status"] = "Допустимые значения: " + ", ".join(ALLOWED_STATUSES)
        else:
            cleaned["status"] = status

    if "priority" in payload:
        priority = payload["priority"]
        if priority not in ALLOWED_PRIORITIES:
            errors["priority"] = "Допустимые значения: " + ", ".join(ALLOWED_PRIORITIES)
        else:
            cleaned["priority"] = priority

    if "project_id" in payload:
        project_id = payload["project_id"]
        if project_id is None:
            cleaned["project_id"] = None
        elif not isinstance(project_id, int) or isinstance(project_id, bool):
            errors["project_id"] = "Поле 'project_id' должно быть целым числом или null"
        elif not get_store().project_exists(project_id):
            errors["project_id"] = f"Проект с id={project_id} не существует"
        else:
            cleaned["project_id"] = project_id

    if "due_date" in payload:
        due_date = payload["due_date"]
        if due_date is None:
            cleaned["due_date"] = None
        elif not isinstance(due_date, str):
            errors["due_date"] = "Поле 'due_date' должно быть строкой в формате YYYY-MM-DD"
        else:
            try:
                date.fromisoformat(due_date)
                cleaned["due_date"] = due_date
            except ValueError:
                errors["due_date"] = "Дата должна быть в формате YYYY-MM-DD"

    if errors:
        raise ValidationError(errors)

    if partial and not cleaned:
        raise ValidationError({"body": "Не передано ни одного изменяемого поля"})

    return cleaned


# ---------------------------------------------------------------------------
# Эндпоинты
# ---------------------------------------------------------------------------
@api_bp.get("/version")
def get_version():
    """Информация о версии и сборке приложения."""
    return jsonify(version_info()), 200


@api_bp.get("/projects")
def list_projects():
    """Список проектов."""
    projects = get_store().list_projects()
    return jsonify(projects), 200


@api_bp.get("/tasks")
def list_tasks():
    """Список задач с необязательной фильтрацией по статусу и проекту."""
    status = request.args.get("status")
    if status is not None and status not in ALLOWED_STATUSES:
        raise ValidationError({"status": "Допустимые значения: " + ", ".join(ALLOWED_STATUSES)})

    project_id = request.args.get("project_id")
    if project_id is not None:
        try:
            project_id = int(project_id)
        except ValueError as exc:
            raise ValidationError({"project_id": "Параметр должен быть целым числом"}) from exc

    tasks = get_store().list_tasks(status=status, project_id=project_id)
    return jsonify(tasks), 200


@api_bp.post("/tasks")
def create_task():
    """Создать задачу. Возвращает 201 и созданный объект."""
    payload = request.get_json(silent=True)
    cleaned = _validate_task_payload(payload, partial=False)
    task = get_store().create_task(cleaned)
    return jsonify(task), 201


@api_bp.get("/tasks/<int:task_id>")
def get_task(task_id: int):
    """Получить задачу по идентификатору."""
    task = get_store().get_task(task_id)
    if task is None:
        return jsonify({"error": "task_not_found", "message": f"Задача с id={task_id} не найдена"}), 404
    return jsonify(task), 200


@api_bp.put("/tasks/<int:task_id>")
def update_task(task_id: int):
    """Обновить задачу (частичное обновление, все поля опциональны)."""
    store = get_store()
    if store.get_task(task_id) is None:
        return jsonify({"error": "task_not_found", "message": f"Задача с id={task_id} не найдена"}), 404

    payload = request.get_json(silent=True)
    cleaned = _validate_task_payload(payload, partial=True)
    task = store.update_task(task_id, cleaned)
    return jsonify(task), 200


@api_bp.delete("/tasks/<int:task_id>")
def delete_task(task_id: int):
    """Удалить задачу."""
    if not get_store().delete_task(task_id):
        return jsonify({"error": "task_not_found", "message": f"Задача с id={task_id} не найдена"}), 404
    return jsonify({"deleted": task_id, "message": "Задача удалена"}), 200
