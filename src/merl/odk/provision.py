"""Create the project, publish the form and create one app user, all with pyodk."""

from __future__ import annotations

import json

from merl.config import FORM_ID, ROOT, RUN
from merl.form.build import versions
from merl.odk.client import PROJECT_FILE, connect

PROJECT_NAME = f"MERL {RUN.name} (synthetic data)"
APP_USER = "field-tablets"


def main() -> dict:
    client = connect()
    existing = [p for p in client.projects.list() if p.name == PROJECT_NAME]
    project_id = (
        existing[0].id if existing else client.post("/projects", json={"name": PROJECT_NAME}).json()["id"]
    )
    client = connect(project_id)
    first = versions()[0]
    if FORM_ID not in [f.xmlFormId for f in client.forms.list()]:
        client.forms.create(definition=ROOT / "forms" / first["file"], form_id=FORM_ID, ignore_warnings=True)
    users = {u["displayName"]: u for u in client.get(f"/projects/{project_id}/app-users").json()}
    if APP_USER not in users or not users[APP_USER].get("token"):
        client.projects.create_app_users(display_names=[APP_USER], forms=[FORM_ID], project_id=project_id)
        users = {u["displayName"]: u for u in client.get(f"/projects/{project_id}/app-users").json()}
    state = {"project_id": project_id, "app_user_token": users[APP_USER]["token"]}
    PROJECT_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROJECT_FILE.write_text(json.dumps(state))
    PROJECT_FILE.chmod(0o600)
    return state | {"form_version": client.forms.get(FORM_ID).version}


def publish_version(version: str) -> str:
    """Publish a later form version, as a form manager would in the middle of a round."""
    from merl.odk.client import project

    client = connect(project()["project_id"])
    if client.forms.get(FORM_ID).version == version:
        return version
    spec = next(v for v in versions() if v["version"] == version)
    client.forms.update(form_id=FORM_ID, definition=ROOT / "forms" / spec["file"])
    return client.forms.get(FORM_ID).version
