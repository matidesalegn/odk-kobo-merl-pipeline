"""Command line entry point: `uv run merl --help`."""

from __future__ import annotations

import json
from typing import Annotated

import typer

from merl.config import load_env

app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False)


@app.callback()
def _main() -> None:
    load_env()


def _show(result) -> None:
    typer.echo(json.dumps(result, indent=1, default=str) if isinstance(result, dict) else str(result))


@app.command()
def sample() -> None:
    """Build the fictional sampling frame, the facility sample and the programme's own records."""
    from merl import reference
    from merl.synth import frame

    n_frame, n_sample = frame.main()
    reference.write_files()
    typer.echo(f"Frame {n_frame} facilities, sample {n_sample}")


@app.command()
def form() -> None:
    """Write the XLSForms from forms/src and validate them with pyxform and ODK Validate."""
    from merl.form import build, validate

    build.main()
    for line in validate.main():
        typer.echo(line)


@app.command("central-setup")
def central_setup() -> None:
    """Create the Central project, publish the form and create the app user."""
    from merl.odk import provision

    state = provision.main()
    typer.echo(f"Project {state['project_id']}, form version {state['form_version']} published")


@app.command()
def generate(round_name: str) -> None:
    """Generate one synthetic round. The endline uses the retraining list read back from Central."""
    from merl.synth import generate as g

    retrained = None
    if round_name == "endline":
        from merl.odk.client import connect, project
        from merl.quality.writeback import retraining_list

        retrained = set(retraining_list(connect(project()["project_id"])))
    _show(g.write(round_name, retrained))


@app.command()
def replay(round_name: str, through_day: Annotated[int | None, typer.Option(help="Stop after this field day")] = None) -> None:
    """Send the round's field events to the local Central, in order."""
    from merl.odk import replay as r

    _show(r.replay(round_name, through_day))


@app.command()
def extract(full_refresh: bool = False, source: str = "central") -> None:
    """Pull new, edited, reviewed and deleted records. Source: central or kobo (live, needs .env)."""
    if source == "kobo":
        from merl.kobo import adapter

        _show(adapter.run(adapter.KoboClient.from_env(), full_refresh))
        return
    from merl.odk import extract as e

    _show(e.run(full_refresh))


@app.command()
def hfc(write_back: bool = True) -> None:
    """Run the high-frequency checks, write the results back to Central and write the HFC report."""
    from merl.odk.client import connect, project
    from merl.quality import hfc as checks
    from merl.quality import report, writeback

    result = checks.run()
    if write_back:
        client = connect(project()["project_id"])
        result["records_written_back"] = writeback.run("odk_central", writeback.central_sender(client))
    result["reports"] = report.write()
    _show(result)


@app.command()
def score() -> None:
    """Compare the flags with the seeded truth: precision and recall."""
    from merl.quality import score as s

    _show(s.run().round(3).to_string(index=False))


@app.command()
def dqa() -> None:
    """Load the reference files and run the data quality assessment."""
    from merl import reference
    from merl.quality import dqa as d

    reference.load()
    _show(d.run()[["survey_round", "standard", "label", "value", "target", "met"]].to_string(index=False))


@app.command()
def marts(select: str = "") -> None:
    """Build and test the dbt models: weighted indicators, the tracking table and the quality marts."""
    from merl import warehouse

    raise typer.Exit(warehouse.dbt_build(select))


@app.command()
def pirs() -> None:
    """Write the indicator reference sheets in docs/merl/pirs."""
    from merl import pirs as p

    typer.echo(f"{p.main()} reference sheets written")


@app.command()
def evaluate() -> None:
    """Run the analysis in the pre-analysis plan and compare the estimate with the injected effect."""
    from merl import evaluation

    _show(evaluation.run())


@app.command()
def export() -> None:
    """Write the aggregated files for Power BI and the report, and the tracking table in CSV and Excel."""
    from merl import exports

    _show(exports.main())


@app.command()
def report() -> None:
    """Write the quarterly MERL report as HTML and PDF."""
    from merl import report as r

    _show(r.main())


@app.command()
def freshness(target_minutes: Annotated[float | None, typer.Option(help="Default: config/operations.yaml")] = None) -> None:
    """Check that new submissions reach the indicators in time. Exits with an error and writes an alert if not."""
    from merl import freshness as f
    from merl.odk.client import connect, project

    project_id = project()["project_id"]
    result = f.check(f.central_arrivals(connect(project_id), project_id), target=target_minutes)
    _show(result)
    if not result["met"]:
        raise typer.Exit(1)


@app.command()
def docs() -> None:
    """Fill the numbers in README.md and docs/ from the last run."""
    from merl import docs as d

    typer.echo("Updated: " + (", ".join(d.main()) or "nothing, the pages already match"))


if __name__ == "__main__":
    app()
