"""Command line entry point: `uv run merl --help`."""

from __future__ import annotations

import typer

from merl.config import load_env

app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False)


@app.callback()
def _main() -> None:
    load_env()


@app.command()
def sample() -> None:
    """Build the fictional sampling frame and draw the facility sample."""
    from merl.synth import frame

    n_frame, n_sample = frame.main()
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


if __name__ == "__main__":
    app()
