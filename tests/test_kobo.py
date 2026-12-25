"""The KoboToolbox adapter against responses recorded from a local KoboToolbox."""

import json

import pytest
import responses

from merl import store
from merl.kobo import adapter
from merl.quality import hfc, writeback

ROOT_URL = "http://kf.kobo.test:8000"


@pytest.fixture
def client(kobo_json):
    return adapter.KoboClient(ROOT_URL, "a-token", kobo_json("asset.json")["uid"])


def _serve_pages(mock, client, kobo_json, pages=(1, 2, 3)):
    for n in pages:
        body = kobo_json(f"data_page_{n}.json")
        url = f"{client.base}/data/" if n == 1 else kobo_json(f"data_page_{n - 1}.json")["next"]
        mock.add(responses.GET, url.split("?")[0], json=body)


@responses.activate
def test_all_pages_land_in_the_shared_schema(warehouse, client, kobo_json):
    _serve_pages(responses, client, kobo_json)
    result = adapter.run(client)
    assert result["rows_read"] == result["submissions_written"] == 14
    rows = store.query("select * from silver.submissions")
    assert set(rows["source"]) == {"kobotoolbox"}
    first = rows[rows["facility_id"] == "C2029"].iloc[0]
    raw = kobo_json("data_page_1.json")["results"][0]
    assert first["outpatient_visits_last_month"] == int(raw["profile/outpatient_visits_last_month"])
    assert (round(first["lat"], 6), round(first["lon"], 6)) == tuple(raw["_geolocation"])
    assert store.query("select count(*) n from silver.staff where instance_id = ?", [first["instance_id"]])["n"][0] == 2


@responses.activate
def test_second_run_asks_only_for_new_records_and_writes_nothing(warehouse, client, kobo_json):
    _serve_pages(responses, client, kobo_json)
    adapter.run(client)
    responses.replace(responses.GET, f"{client.base}/data/", json=kobo_json("data_since.json"))
    result = adapter.run(client)
    query = json.loads(responses.calls[-1].request.params["query"])
    assert query == {"_submission_time": {"$gte": kobo_json("recording.json")["since"]}}
    assert (result["submissions_written"], result["staff_written"], result["silver_written"]) == (0, 0, 0)


@responses.activate
def test_names_and_phones_never_reach_the_warehouse(warehouse, client, kobo_json):
    _serve_pages(responses, client, kobo_json)
    adapter.run(client)
    stored = " ".join(store.query("select payload::varchar p from bronze.submissions")["p"])
    stored += " ".join(store.query("select payload::varchar p from bronze.submission_history")["p"])
    people = [r for n in (1, 2, 3) for r in kobo_json(f"data_page_{n}.json")["results"]]
    private = [r[k] for r in people for k in ("consent_group/respondent_name", "consent_group/respondent_phone") if k in r]
    assert len(private) > 20
    assert "p_" in stored
    assert not [value for value in private if value in stored]


@responses.activate
def test_checks_find_the_recorded_problems_and_write_back_the_status(warehouse, client, kobo_json):
    _serve_pages(responses, client, kobo_json)
    adapter.run(client)
    hfc.run()
    flags = store.query("select instance_id, check_name from quality.hfc_flags")
    names = hfc.rules()["truth_map"]
    expected = {(i, names[p]) for i, ps in kobo_json("recording.json")["problems"].items() for p in ps}
    assert expected <= set(flags.itertuples(index=False, name=None))
    recorded = kobo_json("validation_status_patch.json")
    for i in range(1, 15):
        responses.add(responses.PATCH, f"{client.base}/data/{i}/validation_status/", json=recorded["body"], status=recorded["status_code"])
    sent = writeback.run("kobotoolbox", adapter.sender(client))
    patches = [c.request for c in responses.calls if c.request.method == "PATCH"]
    assert sent == len(patches) == flags["instance_id"].nunique()
    assert all(json.loads(p.body) == {"validation_status.uid": "validation_status_not_approved"} for p in patches)
    assert writeback.run("kobotoolbox", adapter.sender(client)) == 0


def test_recorded_validation_status_maps_to_has_issues(kobo_json):
    parent, _ = adapter.split(kobo_json("data_after_validation.json")["results"][0], b"k")
    assert parent["review_state"] == "hasIssues"


@responses.activate
def test_full_refresh_marks_records_that_are_gone(warehouse, client, kobo_json):
    _serve_pages(responses, client, kobo_json)
    adapter.run(client)
    last = kobo_json("data_page_1.json") | {"next": None}
    responses.replace(responses.GET, f"{client.base}/data/", json=last)
    result = adapter.run(client, full_refresh=True)
    assert result["deleted"] == 14 - len(last["results"])
    assert store.query("select count(*) n from silver.submissions where deleted_at is not null")["n"][0] == result["deleted"]
    left = store.query("select count(*) n from bronze.staff join bronze.submissions using (source, instance_id) where deleted_at is not null")
    assert left["n"][0] == 0, "staff answers of a deleted record are still stored"


@responses.activate
def test_full_refresh_also_clears_records_deleted_by_an_earlier_version(warehouse, client, kobo_json):
    _serve_pages(responses, client, kobo_json)
    adapter.run(client)
    last = kobo_json("data_page_1.json") | {"next": None}
    responses.replace(responses.GET, f"{client.base}/data/", json=last)
    adapter.run(client, full_refresh=True)
    gone = store.query("select instance_id from bronze.submissions where deleted_at is not null")["instance_id"][0]
    with store.connect() as con:  # the version before this one kept these rows
        con.execute("insert into bronze.staff values ('kobotoolbox', ?, 1, '{}', 'x')", [gone])
        con.execute("insert into silver.staff (source, instance_id, position) values ('kobotoolbox', ?, 1)", [gone])
    assert adapter.run(client, full_refresh=True)["deleted"] == 0
    for table in ("bronze.staff", "silver.staff"):
        assert store.query(f"select count(*) n from {table} where instance_id = ?", [gone])["n"][0] == 0, table


@responses.activate
def test_token_is_not_sent_to_another_server(warehouse, client, kobo_json):
    body = kobo_json("data_page_1.json") | {"next": "https://elsewhere.example/data/"}
    responses.add(responses.GET, f"{client.base}/data/", json=body)
    with pytest.raises(RuntimeError):
        adapter.run(client)
