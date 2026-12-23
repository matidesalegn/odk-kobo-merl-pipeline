# Runbook

For the person who keeps the pipeline running. Commands start from the repository's root.

## Every day

| Look at | Where |
| --- | --- |
| Did the last run pass? | Airflow, http://localhost:8088, DAG `merl_pipeline` |
| Are submissions in the indicators in time? | `uv run merl freshness` |
| Alerts | `data/run/<run>/alerts.log`, or the webhook in `MERL_ALERT_WEBHOOK` |
| Flags for the supervisors | `data/run/<run>/reports/`, and the review states on ODK Central |

The target: a new submission is in the indicators within 30 minutes. Airflow starts the pipeline every 15
minutes. Both numbers are in `config/operations.yaml`.

## The freshness alert fired

1. Open the last run in Airflow and find the first failed task.
2. Read its log. The sections below cover the common causes.
3. Fix the cause and clear the failed task. The extract starts at its watermark, so nothing is lost or doubled.
4. Run `uv run merl freshness` again.

## The server is down

Sign: `extract` fails with a connection error, and Airflow retries it twice.

1. Look at the server: `docker ps`, then `make central-logs`.
2. Start it again: `make central-up`. Submissions live in Docker volumes, so a restart keeps them.
3. Tablets keep their records and send them when the server is back. Tell the supervisors not to clear any
   tablet.
4. Run the pipeline. The first extract after a long gap is larger, and that is fine.

## The form changed

Sign: `extract` stops with an unknown field, or a column is suddenly empty.

1. Add the version and its renames to `forms/src/versions.yaml`.
2. Add the new name to the field in `config/field_map.yaml`. Keep the old name in the list.
3. Run `make validate` and `make test`.
4. Run `uv run merl extract --full-refresh`. Old records keep their values, and unchanged rows are not rewritten.

Never delete a question that feeds an indicator without a new indicator version. The history would break.

## The API token or password expired

Sign: `extract` fails with 401 or 403.

- **ODK Central:** put the new password in `central/.state/credentials.env`.
- **KoboToolbox:** make a new token in the account's settings and put it in `.env` as `KOBO_API_TOKEN`.
- Never put either in git, in a log or in a chat. If one leaked, change it first and look for the cause later.

## The database is locked

Sign: `Could not set lock on file`. DuckDB allows one writer. A second command or a second Airflow is running.
Stop the extra one. The retry then passes.

## A dbt test failed

The build stops, the exports keep their last good state, and the freshness check starts to count. Read the failing
test's name, look at the rows it returns, and fix the data at its source or the model. Do not switch the test off.

## Records were edited in KoboToolbox

KoboToolbox does not mark edited records. Run `uv run merl extract --source kobo --full-refresh` once a day, for
example at night, to pick up edits and deletions.

## Start again from nothing

Use a new run name: `MERL_RUN=second make demo`. It gets its own folder and its own Central project. Old runs stay
as they are until you delete their folder yourself.
