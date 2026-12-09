# syntax=docker/dockerfile:1
# Образ TaskFlow API: Python 3.12 (slim), gunicorn, запуск от непривилегированного пользователя.
FROM python:3.12-slim

# Метаданные сборки (передаются из CI через --build-arg).
ARG BUILD_DATE=unknown
ARG GIT_COMMIT=unknown
LABEL org.opencontainers.image.title="TaskFlow API" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.revision="${GIT_COMMIT}"

# Переменные окружения Python: без .pyc, без буферизации логов (важно для CI).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_ENV=production \
    PORT=8000

WORKDIR /app

# curl нужен для HEALTHCHECK и smoke-тестов изнутри контейнера.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Зависимости копируем отдельным слоем — кэш не инвалидируется при правке кода.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Только код приложения: тесты и документация в production-образ не попадают.
COPY app ./app

# Непривилегированный пользователь (UID/GID 1001).
RUN groupadd --system --gid 1001 appuser \
    && useradd --system --uid 1001 --gid appuser --home-dir /app --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

# Проверка живости: docker сам помечает контейнер unhealthy при провале.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

# Один процесс gunicorn: хранилище задач в памяти, иначе воркеры видят разные данные.
# При переходе на PostgreSQL/Redis число воркеров можно увеличить до 2-4.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", \
     "--timeout", "30", "--access-logfile", "-", "--error-logfile", "-", "app.main:app"]
