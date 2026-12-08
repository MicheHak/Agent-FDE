# Commandes du projet ; l'environnement .venv est utilisé s'il existe.
export PATH := $(CURDIR)/.venv/bin:$(PATH)

.PHONY: install dev demo lint test test-e2e up down logs backup eval-interview eval-dossiers

install:
	pip install -r backend/requirements.txt -r backend/requirements-dev.txt

dev:
	DATA_DIR=./.data FRONTEND_DIR=./frontend uvicorn app.main:app --app-dir backend --reload --port 8000

demo:
	FDE_FAKE_LLM=1 ACCESS_PASSWORD= DATA_DIR=./.data FRONTEND_DIR=./frontend uvicorn app.main:app --app-dir backend --reload --port 8000

lint:
	ruff check . && ruff format --check .

# À remonter à 80 à l'étape 7.
test:
	pytest -m "not e2e" --cov --cov-fail-under=0

test-e2e:
	pytest -m e2e

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f app

backup:
	./scripts/backup.sh

eval-interview:
	python evals/run_interview_evals.py

eval-dossiers:
	python evals/run_dossier_evals.py
