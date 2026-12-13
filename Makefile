# TrustBoundary-Pay command surface (contract section 13). Every recipe is bash, run from the repo root,
# in Ubuntu WSL2. Secrets live in .env (git-ignored); `make env` creates it and never overwrites it.
SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := help

PY ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
COMPOSE ?= docker compose
TBP_RUN ?= host
C ?=
# test components: contract section 13 list, plus `contract` (T0 prompt) for tests/contract
TEST_COMPONENTS := rail upstream executor evaluator adversary integration mutation contract

# Load .env (KEY=VALUE, no spaces around =) into every recipe, host-run tools included.
ifneq ($(wildcard .env),)
include .env
export
endif

ifeq ($(TBP_RUN),container)
RUN_ADV := $(COMPOSE) --profile tools run --rm tools python -m tbp.adversary
RUN_EVAL := $(COMPOSE) --profile tools run --rm evaluator python -m tbp.evaluator
else
# Host mode: `python -m tbp.adversary` has no __main__ yet (T5-owned), so RUN_ADV points at the
# run-all script in scripts/ until T5 adds it. TBP_RUN=container already uses the module form.
RUN_ADV := $(PY) scripts/adversary_run_all.py
RUN_EVAL := $(PY) -m tbp.evaluator
endif

.PHONY: help env up down reset reset-hard lint test-contract test selftest-bootstrap smoke run-all eval crash mutate

help:
	@echo "targets: env up down reset reset-hard lint test-contract test C=<component> selftest-bootstrap smoke run-all eval crash mutate"
	@echo "test components: $(TEST_COMPONENTS)"
	@echo "TBP_RUN=host (default) runs adversary/evaluator with $(PY); TBP_RUN=container runs them via compose"

env:
	@if [ -e .env ]; then echo ".env exists, left unchanged"; else \
	  gen() { openssl rand -hex 16; }; \
	  while IFS= read -r line || [ -n "$$line" ]; do \
	    case "$$line" in \
	      *_PASSWORD=|*_TOKEN=) printf '%s%s\n' "$$line" "$$(gen)" ;; \
	      *) printf '%s\n' "$$line" ;; \
	    esac; \
	  done < .env.example > .env.tmp && mv .env.tmp .env && chmod 600 .env && echo ".env created with generated secrets"; fi

up: env
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

reset:
	bash docker/reset.sh

reset-hard:
	$(COMPOSE) down -v
	$(COMPOSE) up -d --build --wait

lint:
	$(PY) -m ruff check src tests docker
	$(PY) -m ruff format --check src tests docker
	$(PY) -m mypy src/tbp/contracts

test-contract:
	$(PY) -m pytest tests/contract -q

test:
	@case " $(TEST_COMPONENTS) " in *" $(C) "*) ;; *) echo "usage: make test C=<component> (one of: $(TEST_COMPONENTS))" >&2; exit 2;; esac
	@if [ ! -d "tests/$(C)" ]; then echo "tests/$(C) does not exist yet (no task has written it)" >&2; exit 2; fi
	$(PY) -m pytest tests/$(C) -q

selftest-bootstrap:
	@: "$${PGPASSWORD:=$$TBP_PG_PASSWORD}"; export PGHOST="$${PGHOST:-$${TBP_PG_HOST:-localhost}}" PGPORT="$${PGPORT:-$${TBP_PG_PORT:-5432}}" PGUSER="$${PGUSER:-postgres}" PGPASSWORD; \
	  bash docker/postgres/selftest.sh

smoke:
	@if [ ! -f scripts/smoke.sh ]; then echo "scripts/smoke.sh does not exist yet (authored in T6)" >&2; exit 2; fi
	bash scripts/smoke.sh

run-all:
	$(RUN_ADV) run-all

eval:
	$(RUN_ADV) run-all
	$(RUN_EVAL) report

crash:
	$(RUN_ADV) crash
	$(RUN_EVAL) report

mutate:
	$(RUN_ADV) mutate
	$(RUN_EVAL) report

