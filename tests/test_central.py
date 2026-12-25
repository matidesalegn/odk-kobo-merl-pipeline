"""The ODK Central extractor and write-back, offline, against answers recorded from a local ODK Central."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from merl import store
from merl.odk import extract
from merl.quality import hfc, writeback


class Replay:
    """Answers GET requests from the recording. An unexpected request is an error."""

    def __init__(self, project_id: int, calls: list[dict]) -> None:
        self.project_id = project_id
        self.answers = {self.key(c["path"], c["params"]): c["body"] for c in calls}

    @staticmethod
    def key(path, params):
        return path + json.dumps(params, sort_keys=True)

    def get(self, path, params=None):
        body = self.answers[self.key(path, params)]
        content = body.encode() if isinstance(body, str) else b""
        return SimpleNamespace(json=lambda: body, content=content, raise_for_status=lambda: None)


@pytest.fixture
def recording():
    from conftest import FIXTURES

    return json.loads((FIXTURES / "central" / "recording.json").read_text())


@pytest.fixture
def runs(recording):
    return {r["step"]: Replay(recording["project_id"], r["calls"]) for r in recording["runs"]}


def test_first_run_lands_records_and_their_staff(warehouse, runs):
    result = extract.run(client=runs["first"])
    assert result["submissions_written"] == 4
    assert result["staff_written"] == store.query("select count(*) n from silver.staff")["n"][0] > 0
    assert store.query("select count(*) n from silver.submissions where facility_id is not null and lon is not null")["n"][0] == 4


def test_an_edit_and_a_deletion_arrive_in_the_next_run(warehouse, runs, recording):
    extract.run(client=runs["first"])
    with store.connect() as con:  # the record was edited once before somebody deleted it
        con.execute("insert into bronze.submission_diffs values ('odk_central', ?, 'v1', 'services/staff_total', '4', '6')", [recording["deleted"]])
    result = extract.run(client=runs["changed"])
    assert (result["submissions_written"], result["deleted"]) == (2, 1)
    rows = store.query("select instance_id, edits, deleted_at from silver.submissions").set_index("instance_id")
    assert rows.loc[recording["edited"], "edits"] == 1
    assert rows["deleted_at"].notna().to_dict()[recording["deleted"]]
    assert store.query("select payload::varchar p from bronze.submissions where instance_id = ?", [recording["deleted"]])["p"][0] == "{}"
    for table in ("bronze.submission_history", "bronze.submission_diffs", "bronze.staff"):
        kept = store.query(f"select count(*) n from {table} where instance_id = ?", [recording["deleted"]])["n"][0]
        assert kept == 0, f"{table} still holds answers of a deleted record"


def test_a_rerun_with_no_new_data_writes_0_rows(warehouse, runs):
    extract.run(client=runs["first"])
    extract.run(client=runs["changed"])
    before = store.query("select * from bronze.submissions order by instance_id")
    result = extract.run(client=runs["again"])
    assert (result["submissions_written"], result["staff_written"], result["silver_written"]) == (0, 0, 0)
    assert before.equals(store.query("select * from bronze.submissions order by instance_id"))


def test_names_and_phones_never_reach_the_warehouse(warehouse, runs, recording):
    extract.run(client=runs["first"])
    raw = json.dumps(recording["runs"][0]["calls"])
    stored = store.query("select string_agg(payload::varchar, ' ') p from bronze.submissions")["p"][0]
    private = set(re.findall(r'"respondent_(?:name|phone)": "([^"]+)"', raw))
    assert len(private) >= 4 and not any(v in stored for v in private)


def test_write_back_sends_a_comment_and_a_review_state_once(warehouse, runs, recording):
    extract.run(client=runs["first"])
    extract.run(client=runs["changed"])
    hfc.run()
    sent = []
    client = SimpleNamespace(submissions=SimpleNamespace(
        add_comment=lambda instance_id, comment, form_id: sent.append(("comment", instance_id, comment)),
        review=lambda instance_id, review_state, form_id: sent.append(("review", instance_id, review_state))))  # fmt: skip
    written = writeback.run("odk_central", writeback.central_sender(client))
    assert written >= 1
    assert ("review", recording["edited"], "hasIssues") in sent
    assert any(kind == "comment" and who == recording["edited"] and "(late_edit)" in text for kind, who, text in sent)
    count = len(sent)
    assert writeback.run("odk_central", writeback.central_sender(client)) == 0
    assert len(sent) == count
