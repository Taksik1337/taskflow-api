"""Точка входа TaskFlow API.

Локальный запуск:
    python -m app.main

В контейнере приложение запускается через gunicorn (см. Dockerfile):
    gunicorn --bind 0.0.0.0:8000 --workers 2 'app.main:app'
"""

import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    print(f"TaskFlow API запускается на http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
