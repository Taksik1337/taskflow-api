"""Версия и метаданные сборки TaskFlow API.

Значения BUILD_DATE и GIT_COMMIT подставляются CI-системой (Jenkins / GitHub
Actions) через переменные окружения. Если переменные не заданы, используется
значение "unknown", чтобы приложение оставалось работоспособным и при
локальном запуске.
"""

import os

# Версия приложения. Меняется вручную при выпуске релиза (SemVer).
VERSION = "1.4.0"

# Дата и время сборки образа, например: 2025-03-14T10:15:00Z
BUILD_DATE = os.environ.get("BUILD_DATE", "unknown")

# Короткий SHA коммита, из которого собран образ.
GIT_COMMIT = os.environ.get("GIT_COMMIT", "unknown")[:12]

# Имя сервиса — используется в /health и в логах.
SERVICE_NAME = "taskflow-api"


def version_info() -> dict:
    """Вернуть метаданные сборки в виде словаря для JSON-ответа."""
    return {
        "service": SERVICE_NAME,
        "version": VERSION,
        "build_date": BUILD_DATE,
        "commit": GIT_COMMIT,
        "environment": os.environ.get("APP_ENV", "local"),
    }
