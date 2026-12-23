"""The extractor against a real local ODK Central. Run with: make test-live

Each run makes its own project on the server, so it never touches the demo's data.
"""

import copy
import json
import uuid

import pytest

from merl import store
from merl.config import FORM_ID, ROOT
from merl.form.build import versions
from merl.odk import client as odk
from merl.odk import extract
from merl.quality import hfc, writeback
from merl.synth import generate

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def server():
    if not (odk.STATE / "credentials.env").exists():
        pytest.skip("no local ODK Central")
    client = odk.connect()
    project = client.post("/projects", json={"name": f"live test {uuid.uuid4().hex[:8]}"}).json()["id"]
    client = odk.connect(project)
    client.forms.create(definition=ROOT / "forms" / versions()[0]["file"], form_id=FORM_ID, ignore_warnings=True)
    return client


def test_versions_edits_reviews_and_deletions(warehouse, server):
    events, truth = generate.generate("baseline")
    clean = {s["instance_id"] for s in truth["submissions"] if not s["problems"] and not s["look_alike"]}
    submits = [e for e in events if e["kind"] == "submit" and e["instance_id"] in clean and "<consent>yes" in e["xml"]][:4]
    for e in submits:
        server.submissions.create(xml=e["xml"], form_id=FORM_ID)
    ids = [e["instance_id"] for e in submits]

    first = extract.run(client=server)
    assert first["submissions_written"] == 4
    assert extract.run(client=server)["submissions_written"] == 0
    before = store.query("select instance_id, outpatient_visits_last_month v from silver.submissions order by 1")
    assert before["v"].notna().any()

    # The form changes: version 2 renames a question. Central's feed then drops the old name.
    server.forms.update(form_id=FORM_ID, definition=ROOT / "forms" / versions()[1]["file"])
    raw = server.get(f"/projects/{server.project_id}/forms/{FORM_ID}.svc/Submissions").json()["value"]
    assert all("outpatient_visits_last_month" not in r["profile"] for r in raw)
    new = submits[0]["xml"].replace(ids[0], f"uuid:{uuid.uuid4()}")
    new = new.replace("outpatient_visits_last_month", "opd_visits_last_month").replace(versions()[0]["version"], versions()[1]["version"])
    server.submissions.create(xml=new, form_id=FORM_ID)

    # Even a full refresh keeps the old answers, and the new name lands in the same column.
    result = extract.run(full_refresh=True, client=server)
    assert result["submissions_written"] == 1
    after = store.query("select instance_id, outpatient_visits_last_month v, form_version from silver.submissions order by 1")
    merged = before.merge(after, on="instance_id")
    assert merged["v_x"].equals(merged["v_y"])
    assert after.loc[after["form_version"] == versions()[1]["version"], "v"].notna().all()

    # An edit to a scored answer is found by its diff, and the flag goes back to the server.
    edited = copy.deepcopy(submits[1])
    new_id = f"uuid:{uuid.uuid4()}"
    xml = edited["xml"].replace(f">{ids[1]}</", f">{new_id}</").replace("</instanceID>", f"</instanceID><deprecatedID>{ids[1]}</deprecatedID>")
    start, end = xml.index("<medicines>"), xml.index("</medicines>")
    xml = xml[:start] + "<medicines>zinc" + xml[end:]
    server.submissions._put(instance_id=ids[1], form_id=FORM_ID, xml=xml)
    server.delete(f"/projects/{server.project_id}/forms/{FORM_ID}/submissions/{ids[2]}").raise_for_status()
    changed = extract.run(client=server)
    assert (changed["submissions_written"], changed["deleted"]) == (2, 1)
    assert store.query("select payload::varchar p from bronze.submissions where instance_id = ?", [ids[2]])["p"][0] == "{}"

    hfc.run()
    assert writeback.run("odk_central", writeback.central_sender(server)) >= 1
    assert server.submissions.get(instance_id=ids[1], form_id=FORM_ID).reviewState == "hasIssues"
    notes = server.submissions.list_comments(instance_id=ids[1], form_id=FORM_ID)
    assert any("(late_edit)" in n.body for n in notes)
    assert writeback.run("odk_central", writeback.central_sender(server)) == 0

    # The review state comes back once, then a rerun writes nothing.
    assert extract.run(client=server)["submissions_written"] >= 1
    again = extract.run(client=server)
    assert (again["submissions_written"], again["staff_written"], again["silver_written"]) == (0, 0, 0)
    assert json.loads(store.query("select payload::varchar p from bronze.submissions where instance_id = ?", [ids[1]])["p"][0])["medicines_group/medicines"] == "zinc"
