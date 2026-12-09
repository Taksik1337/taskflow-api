# Makefile для TaskFlow API.
# ВНИМАНИЕ: рецепты должны начинаться с символа табуляции (Makefile-синтаксис).

IMAGE_NAME ?= taskflow-api
IMAGE_TAG  ?= local
PYTHON     ?= python

.PHONY: help install test lint build run up-staging up-prod down clean

help:  ## Показать список целей
	@echo "Доступные цели:"
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-14s %s\n", $$1, $$2}'

install:  ## Установить зависимости для разработки
	$(PYTHON) -m pip install -r requirements-dev.txt

test:  ## Запустить модульные тесты
	$(PYTHON) -m pytest -q

lint:  ## Проверить код линтером flake8
	$(PYTHON) -m flake8 app tests --max-line-length=120

build:  ## Собрать Docker-образ
	docker build -t $(IMAGE_NAME):$(IMAGE_TAG) .

run:  ## Запустить контейнер локально на порту 8081
	docker run --rm -p 8081:8000 --name taskflow-local $(IMAGE_NAME):$(IMAGE_TAG)

up-staging:  ## Поднять staging (порт 8081)
	docker compose -f deploy/staging/docker-compose.yml up -d --build

up-prod:  ## Поднять production (порт 8080)
	docker compose -f deploy/production/docker-compose.yml up -d --build

down:  ## Остановить оба окружения
	docker compose -f deploy/staging/docker-compose.yml down --remove-orphans
	docker compose -f deploy/production/docker-compose.yml down --remove-orphans

clean:  ## Удалить временные файлы Python
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf .pytest_cache .coverage htmlcov reports
