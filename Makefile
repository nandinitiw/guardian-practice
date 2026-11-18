SHELL := /bin/bash
PY := backend/.venv/bin/python

.PHONY: setup dev backend frontend test validate seed build

setup:
	cd backend && (test -d .venv || uv venv --python 3.13 .venv || python3 -m venv .venv)
	cd backend && (uv pip install --python .venv/bin/python -e '.[dev]' || .venv/bin/pip install -e '.[dev]')
	cd frontend && npm install --no-fund --no-audit
	test -f .env || cp .env.example .env

dev:
	@test -d backend/.venv || $(MAKE) setup
	@echo "Backend http://127.0.0.1:8000  |  App http://localhost:5173"
	@trap 'kill 0' EXIT; \
	(cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app) & \
	(cd frontend && npm run dev -- --strictPort) & \
	wait

backend:
	cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app

frontend:
	cd frontend && npm run dev -- --strictPort

validate:
	cd backend && .venv/bin/python -m app.scenarios.validate

test: validate
	cd backend && .venv/bin/python -m pytest -q
	cd frontend && npm run typecheck && npm test

seed:
	cd backend && .venv/bin/python -m app.seed

build:
	cd frontend && npm run build
