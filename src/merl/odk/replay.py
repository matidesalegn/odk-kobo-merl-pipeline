"""Play the generated field events into a local Central, day by day, as tablets and supervisors would.

New records go to the OpenRosa submission API with the app user's token. Edits, deletions and the
form update use the web user, because an app user cannot do them.
"""

from __future__ import annotations

import json

import requests

from merl.config import FORM_ID, RUN
from merl.odk.client import connect, credentials, harden, project
from merl.odk.provision import publish_version
from merl.synth.generate import SYNTHETIC

STATE = RUN / "replay_state.json"


def _state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


class Field:
    def __init__(self) -> None:
        self.project = project()
        self.client = connect(self.project["project_id"])
        self.tablet = harden(requests.Session())
        base = credentials().url
        self.openrosa = f"{base}/v1/key/{self.project['app_user_token']}/projects/{self.project['project_id']}/submission"
        self.current_id: dict[str, str] = {}

    def submit(self, event: dict) -> None:
        response = self.tablet.post(
            self.openrosa,
            headers={"X-OpenRosa-Version": "1.0"},
            files={"xml_submission_file": ("submission.xml", event["xml"].encode(), "text/xml")},
        )
        response.raise_for_status()

    def edit(self, event: dict) -> None:
        self.client.submissions._put(instance_id=event["root_id"], form_id=FORM_ID, xml=event["xml"])

    def delete(self, event: dict) -> None:
        path = f"/projects/{self.project['project_id']}/forms/{FORM_ID}/submissions/{event['instance_id']}"
        self.client.delete(path).raise_for_status()

    def publish(self, event: dict) -> None:
        publish_version(event["version"])


def replay(round_name: str, through_day: int | None = None) -> dict:
    """Send the events that are due and not yet sent. Running it again sends nothing twice."""
    lines = (SYNTHETIC / round_name / "events.jsonl").read_text().splitlines()
    events = [json.loads(line) for line in lines]
    state = _state()
    done = state.get(round_name, 0)
    field, sent = Field(), {}
    try:
        for position, event in enumerate(events):
            if position < done:
                continue
            if through_day is not None and event["day"] > through_day:
                break
            getattr(field, event["kind"])(event)
            sent[event["kind"]] = sent.get(event["kind"], 0) + 1
            state[round_name] = position + 1
    finally:
        STATE.write_text(json.dumps(state))
    return sent
