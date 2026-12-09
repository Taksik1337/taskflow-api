"""Фабрика приложения TaskFlow API.

Создаёт Flask-приложение, регистрирует blueprint с REST API и
централизованные обработчики ошибок, возвращающие JSON (а не HTML),
чтобы клиенты API всегда получали предсказуемый формат ответа.
"""

import os
from datetime import datetime, timezone

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from app.api import TaskStore, ValidationError, api_bp
from app.version import BUILD_DATE, GIT_COMMIT, SERVICE_NAME, VERSION


def create_app(config: dict | None = None) -> Flask:
    """Создать и настроить экземпляр Flask-приложения.

    :param config: необязательный словарь с переопределением конфигурации
                   (используется в тестах: {"TESTING": True}).
    """
    app = Flask(__name__)
    app.config.update(
        APP_NAME=os.environ.get("APP_NAME", "TaskFlow API"),
        ENVIRONMENT=os.environ.get("APP_ENV", "local"),
        JSON_SORT_KEYS=False,
    )
    if config:
        app.config.update(config)

    # Кириллица в JSON-ответах должна передаваться как UTF-8, а не \uXXXX.
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    # Хранилище создаётся на каждое приложение — тесты полностью изолированы.
    app.extensions["task_store"] = TaskStore()

    app.register_blueprint(api_bp)

    @app.get("/health")
    def health():
        """Проверка живости сервиса (используется Docker HEALTHCHECK и CI)."""
        return jsonify(
            {
                "status": "ok",
                "service": SERVICE_NAME,
                "version": VERSION,
                "build_date": BUILD_DATE,
                "commit": GIT_COMMIT,
                "environment": app.config["ENVIRONMENT"],
                "timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            }
        ), 200

    @app.get("/")
    def index():
        """Короткая справка по доступным эндпоинтам."""
        return jsonify(
            {
                "service": SERVICE_NAME,
                "version": VERSION,
                "docs": "см. README.md",
                "endpoints": [
                    "GET /health",
                    "GET /api/v1/version",
                    "GET /api/v1/projects",
                    "GET /api/v1/tasks",
                    "POST /api/v1/tasks",
                    "GET /api/v1/tasks/<id>",
                    "PUT /api/v1/tasks/<id>",
                    "DELETE /api/v1/tasks/<id>",
                ],
            }
        ), 200

    @app.errorhandler(ValidationError)
    def handle_validation_error(error: ValidationError):
        """Ошибки валидации — всегда 400 с перечнем проблемных полей."""
        return jsonify(
            {
                "error": "validation_error",
                "message": str(error),
                "details": error.details,
            }
        ), 400

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException):
        """Стандартные HTTP-ошибки (404, 405, ...) в формате JSON."""
        return jsonify(
            {
                "error": (error.name or "http_error").lower().replace(" ", "_"),
                "message": error.description,
            }
        ), error.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        """Непредвиденные исключения — 500 без утечки внутренних деталей."""
        app.logger.exception("Необработанная ошибка: %s", error)
        return jsonify(
            {
                "error": "internal_error",
                "message": "Внутренняя ошибка сервера",
            }
        ), 500

    return app
