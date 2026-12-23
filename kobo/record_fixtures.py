"""Record KoboToolbox API v2 responses from a local KoboToolbox, for the adapter tests.

Start the server first: docker compose -f kobo/compose.yml up --detach
The records are synthetic. Nothing here talks to a public KoboToolbox server.
"""

from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path

import requests

from merl.config import ROOT, RUN
from merl.synth import generate

BASE = "http://127.0.0.1:8001"
USER, PASSWORD = "fieldteam", "recorder-only"  # noqa: S105  (throwaway, this computer only)
OUT = ROOT / "tests" / "fixtures" / "kobo"
RECORDS = 14


def session(host: str) -> requests.Session:
    s = requests.Session()
    s.trust_env = False
    s.headers["Host"] = f"{host}.kobo.test:8000"
    return s


def wait_until_ready(s: requests.Session) -> str:
    for _ in range(120):
        try:
            r = s.get(f"{BASE}/token/?format=json", auth=(USER, PASSWORD), timeout=10)
            if r.ok:
                return r.json()["token"]
        except requests.ConnectionError:
            pass
        time.sleep(3)
    raise SystemExit("The local KoboToolbox did not start")


def deploy_form(s: requests.Session) -> dict:
    content = base64.b64encode((ROOT / "forms" / "facility_readiness.xlsx").read_bytes()).decode()
    job = s.post(f"{BASE}/api/v2/imports/", params={"format": "json"}, data={
        "base64Encoded": f"data:application/xls;base64,{content}", "name": "Facility readiness (synthetic)", "library": "false"}).json()
    for _ in range(30):
        done = s.get(f"{BASE}/api/v2/imports/{job['uid']}/", params={"format": "json"}).json()
        if done["status"] != "processing":
            break
        time.sleep(1)
    uid = done["messages"]["created"][0]["uid"]
    s.post(f"{BASE}/api/v2/assets/{uid}/deployment/", params={"format": "json"}, json={"active": True}).raise_for_status()
    return s.get(f"{BASE}/api/v2/assets/{uid}/", params={"format": "json"}).json()


def for_kobo(xml: str, asset: dict) -> str:
    """KoboToolbox names the root node after the asset and adds its own two ids."""
    uid = asset["uid"]
    xml = re.sub(r"<data [^>]*>", f'<{uid} xmlns:jr="http://openrosa.org/javarosa" id="{uid}" version="{asset["version_id"]}">'
                 f"<formhub><uuid>{asset['deployment__uuid']}</uuid></formhub>", xml, count=1)
    return xml.replace("</data>", f"<__version__>{asset['version_id']}</__version__></{uid}>")


def main() -> None:
    kf, kc = session("kf"), session("kc")
    token = wait_until_ready(kf)
    kf.headers["Authorization"] = kc.headers["Authorization"] = f"Token {token}"
    asset = deploy_form(kf)
    uid = asset["uid"]

    folder = RUN / "synthetic" / "baseline"
    if not folder.exists():
        generate.write("baseline")
    events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
    truth = json.loads((RUN / "truth" / "baseline.json").read_text())["submissions"]
    problem = {t["instance_id"]: t["problems"] for t in truth}
    submits = {e["instance_id"]: e["xml"] for e in events if e["kind"] == "submit" and e["instance_id"] in problem}
    # A few records with each kind of problem, then clean ones.
    chosen: list[str] = []
    for kind in ("out_of_range", "gps_displaced", "speeder", "logic_break"):
        chosen += [i for i in submits if problem[i] == [kind]][:1]
    chosen += [i for i in submits if not problem[i]][: RECORDS - len(chosen)]
    for instance_id in chosen:
        reply = kc.post(f"{BASE}/{USER}/submission", headers={"X-OpenRosa-Version": "1.0"},
                files={"xml_submission_file": ("s.xml", for_kobo(submits[instance_id], asset).encode(), "text/xml")})
        if not reply.ok:
            raise SystemExit(f"{reply.status_code}: {reply.text[:500]}")

    OUT.mkdir(parents=True, exist_ok=True)
    save = lambda name, body: (OUT / name).write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n")  # noqa: E731
    page, url, params = 1, f"{BASE}/api/v2/assets/{uid}/data/", {"format": "json", "limit": 6, "sort": '{"_id":1}'}
    while url:
        body = kf.get(url, params=params).json()
        save(f"data_page_{page}.json", body)
        url = body["next"].replace("http://kf.kobo.test:8000", BASE) if body["next"] else None
        params, page = None, page + 1

    first = json.loads((OUT / "data_page_1.json").read_text())["results"][0]
    reply = kf.patch(f"{BASE}/api/v2/assets/{uid}/data/{first['_id']}/validation_status/", params={"format": "json"},
                     json={"validation_status.uid": "validation_status_not_approved"})
    save("validation_status_patch.json", {"status_code": reply.status_code, "body": reply.json()})
    query = json.dumps({"_id": first["_id"]})
    save("data_after_validation.json", kf.get(f"{BASE}/api/v2/assets/{uid}/data/", params={"format": "json", "query": query}).json())
    since = json.loads((OUT / f"data_page_{page - 1}.json").read_text())["results"][-1]["_submission_time"]
    query = json.dumps({"_submission_time": {"$gte": since}})
    save("data_since.json", kf.get(f"{BASE}/api/v2/assets/{uid}/data/", params={"format": "json", "query": query}).json())
    save("asset.json", {k: asset[k] for k in ("uid", "name", "version_id", "deployment__active", "deployment__uuid", "owner__username")})
    save("recording.json", {"recorded_from": "local KoboToolbox, image kobotoolbox/kpi:2.026.43d", "recorded_on": time.strftime("%Y-%m-%d"),
                            "records": len(chosen), "since": since, "problems": {i: problem[i] for i in chosen}})
    print(f"{len(chosen)} records sent, {page - 1} pages recorded in {Path(OUT).relative_to(ROOT)}")


if __name__ == "__main__":
    main()
