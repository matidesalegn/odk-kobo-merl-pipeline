# Everything runs locally. `make demo` goes from a clean clone to the exports, the report and the dashboard files.
SHELL := /bin/bash
RUN := uv run

.PHONY: help setup validate central-up central-down central-logs test test-live

help:
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | expand -t 22

setup: ## Install the pinned Python packages
	uv sync --locked

validate: setup ## Build the XLSForms and validate them with pyxform and ODK Validate
	$(RUN) merl form

central-up: setup ## Start a local ODK Central and publish the form
	./central/up.sh
	$(RUN) merl central-setup

central-down: ## Stop the local ODK Central (its data stays in Docker volumes)
	./central/down.sh

central-logs: ## Show the last lines of the Central logs
	@read -r -a c < central/.state/compose.cmd; "$${c[@]}" logs --tail 50 service nginx

test: setup ## Run the offline tests
	$(RUN) pytest

test-live: setup ## Run the extractor tests against the local ODK Central
	$(RUN) pytest -m live
