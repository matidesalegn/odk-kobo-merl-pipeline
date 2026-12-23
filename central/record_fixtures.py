"""Record what a real local ODK Central answers, for the offline tests.

    make central-up && uv run python central/record_fixtures.py

It makes its own project, sends four synthetic records, runs the extractor, edits one record and deletes
another, runs the extractor again and once more. Every GET is saved with its answer.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from pathlib import Path

os.environ.setdefault("MERL_DB", str(Path(tempfile.mkdtemp()) / "record.duckdb"))
os.environ.setdefault("MERL_PSEUDONYM_KEY", "test-key")

from merl.config import FORM_ID, ROOT  # noqa: E402
from merl.form.build import versions  # noqa: E402
from merl.odk import client as odk  # noqa: E402
from merl.odk import extract  # noqa: E402
from merl.synth import generate  # noqa: E402

OUT = ROOT / "tests" / "fixtures" / "central" / "recording.json"


class Recorder:
    """Passes GET requests through and keeps the answers."""

    def __init__(self, client) -> None:
        self.client, self.project_id, self.calls = client, client.project_id, []

    def get(self, path, params=None):
        response = self.client.get(path, params=params)
        body = response.json() if "json" in response.headers.get("content-type", "") else response.text
        text = json.dumps(body).replace(odk.credentials().url, "https://central.example")
        self.calls.append({"path": path, "params": params, "body": json.loads(text)})
        return response


def main() -> None:
    admin = odk.connect()
    project = admin.post("/projects", json={"name": f"fixtures {uuid.uuid4().hex[:8]}"}).json()["id"]
    client = odk.connect(project)
    client.forms.create(definition=ROOT / "forms" / versions()[0]["file"], form_id=FORM_ID, ignore_warnings=True)
    events, truth = generate.generate("baseline")
    clean = {s["instance_id"] for s in truth["submissions"] if not s["problems"] and not s["look_alike"]}
    records = [e for e in events if e["kind"] == "submit" and e["instance_id"] in clean and "<consent>yes" in e["xml"]][:4]
    for e in records:
        client.submissions.create(xml=e["xml"], form_id=FORM_ID)
    ids = [e["instance_id"] for e in records]

    runs = []
    for step in ("first", "changed", "again"):
        if step == "changed":
            new_id = "uuid:00000000-0000-4000-8000-000000000001"
            xml = records[1]["xml"].replace(f">{ids[1]}</", f">{new_id}</").replace("</instanceID>", f"</instanceID><deprecatedID>{ids[1]}</deprecatedID>")
            start, end = xml.index("<medicines>"), xml.index("</medicines>")
            client.submissions._put(instance_id=ids[1], form_id=FORM_ID, xml=xml[:start] + "<medicines>zinc" + xml[end:])
            client.delete(f"/projects/{project}/forms/{FORM_ID}/submissions/{ids[2]}").raise_for_status()
        recorder = Recorder(client)
        result = extract.run(client=recorder)
        runs.append({"step": step, "result": result, "calls": recorder.calls})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"source": "ODK Central v2026.4.1, local, synthetic records", "project_id": project, "edited": ids[1], "deleted": ids[2], "runs": runs}, indent=1) + "\n")
    print(json.dumps([r["result"] for r in runs]), OUT.stat().st_size)


if __name__ == "__main__":
    main()
