"""Save one flagged synthetic record as the local ODK Central returns it, for the video.

    uv run python docs/video/save_evidence.py
"""

from __future__ import annotations

import json
from pathlib import Path

from merl import store
from merl.config import FORM_ID
from merl.odk.client import connect, project

OUT = Path(__file__).with_name("evidence.json")


def main() -> None:
    client = connect(project()["project_id"])
    row = store.query(
        """select f.instance_id, s.district_code, s.survey_round, s.enumerator_id, s.form_version from quality.hfc_flags f join silver.submissions s using (instance_id)
           where f.source = 'odk_central' and s.deleted_at is null and f.check_name = 'gps_outside' order by s.submitted_at limit 1""").iloc[0]
    sub = client.submissions.get(instance_id=row["instance_id"], form_id=FORM_ID)
    notes = client.submissions.list_comments(instance_id=row["instance_id"], form_id=FORM_ID)
    version = client.get("/users/current").status_code
    assert version == 200
    OUT.write_text(json.dumps({
        "source": "GET /submissions/{id} and /comments on the local ODK Central",
        "record": {k: str(row[k]) for k in ("survey_round", "district_code", "enumerator_id", "form_version")},
        "reviewState": sub.reviewState, "comments": [n.body for n in notes]}, indent=1) + "\n")
    print(OUT.read_text())


if __name__ == "__main__":
    main()
