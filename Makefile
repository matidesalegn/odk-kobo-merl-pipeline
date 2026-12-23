# Everything runs locally. `make demo` goes from a clean clone to the dashboard files and the report.
SHELL := /bin/bash
export MERL_RUN ?= demo
PY := uv run --frozen
MERL := $(PY) merl

.PHONY: help setup quarto validate central-up central-down central-logs demo baseline endline build pipeline powerbi preview test test-live lint ci airflow schemas video

help:
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | expand -t 16

setup: ## Install the pinned Python packages
	uv sync --locked --quiet

quarto: ## Unpack a pinned Quarto into .tools
	./tools/get_quarto.sh

validate: setup ## Build the XLSForms and validate them with pyxform and ODK Validate
	$(MERL) form

central-up: setup ## Start a local ODK Central and publish the form
	./central/up.sh
	$(MERL) central-setup

central-down: ## Stop the local ODK Central (its data stays in Docker volumes)
	./central/down.sh

central-logs: ## Show the last lines of the Central logs
	@read -r -a c < central/.state/compose.cmd; "$${c[@]}" logs --tail 50 service nginx

demo: validate quarto central-up baseline endline build powerbi ## Everything, from nothing to the dashboard files and the report
	$(MERL) freshness
	$(MERL) docs
	@echo "Done. Open reports/quarterly-report.html and exports/indicator_tracking_table.xlsx"

baseline: ## Send the baseline to Central, extract it, check it and write the flags back
	$(MERL) sample
	$(MERL) generate baseline
	$(MERL) replay baseline
	$(MERL) extract
	$(MERL) hfc

endline: ## The same for the endline. Refresher training follows from the flags on Central
	$(MERL) generate endline
	$(MERL) replay endline
	$(MERL) extract
	$(MERL) hfc

build: ## Assess the data, build the indicators, evaluate, export and report
	$(MERL) score
	$(MERL) dqa
	$(MERL) marts
	$(MERL) evaluate
	$(MERL) export
	$(MERL) report

pipeline: ## One pass of the scheduled pipeline, without Airflow
	$(MERL) extract
	$(MERL) hfc
	$(MAKE) --no-print-directory build
	$(MERL) freshness

powerbi: ## Write the Power BI model, the report files and the expected DAX answers
	$(PY) python powerbi/tools/build_model.py
	$(PY) python powerbi/tools/build_report.py
	$(PY) python powerbi/tools/expected_values.py
	$(PY) python powerbi/tools/check_model.py powerbi/Merl.SemanticModel/definition | tail -1

preview: ## Draw the layout preview of the Power BI pages (this is not Power BI)
	$(PY) python powerbi/tools/preview.py

schemas: ## Check the report files against Microsoft's published JSON schemas
	[ -d .schemas/.git ] || git clone --quiet --depth 1 https://github.com/microsoft/json-schemas .schemas
	SCHEMAS_DIR=.schemas $(PY) python powerbi/tools/validate_report.py

lint: setup ## Check the Python code
	$(PY) ruff check .

test: setup ## Run the offline tests
	$(PY) pytest --junitxml=data/run/$(MERL_RUN)/pytest-offline.xml

test-live: setup ## Run the extractor test against the local ODK Central
	$(PY) pytest -m live --junitxml=data/run/$(MERL_RUN)/pytest-live.xml

ci: lint validate test ## What the GitHub workflow runs

airflow: ## Airflow with the scheduled pipeline, on http://localhost:8088
	./airflow/airflow.sh standalone

video: ## Make the captioned slideshow and the GIF from the pictures of the last run
	$(PY) python docs/video/make_video.py
