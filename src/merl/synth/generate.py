"""Generate one survey round as a stream of field events, with known problems at known rates.

The output is what a field team would produce: OpenRosa XML submissions, edits, a form update and two
test records that a supervisor deletes. The seeded truth is written apart, and only the scoring and
evaluation reports read it.
"""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np
from lxml import etree

from merl import boundaries
from merl.config import FORM_ID, ROOT, RUN, TRUTH, items, programme
from merl.form.build import enumerators, versions
from merl.synth import model as m
from merl.synth.frame import read_sample

EAT = timezone(timedelta(hours=3))
SYNTHETIC = RUN / "synthetic"
PRE_ANALYSIS_PLAN = ROOT / "docs" / "merl" / "pre-analysis-plan.md"
FIRST_NAMES = "Akello Birungi Chandia Draru Etyang Kato Lakot Mirembe Nambi Okot Pacutho Ssali Tumwine Wafula".split()
LAST_NAMES = "Example Sample Test Demo Fictional Placeholder".split()
CADRES = ["clinical_officer", "nurse", "midwife", "lab", "other"]
OPTIONAL = ["catchment_population", "outpatient_visits_last_month", "respondent_phone"]


@dataclass
class Submission:
    instance_id: str
    facility_id: str
    enumerator_id: str
    version: str
    answers: dict
    staff: list[dict]
    start: datetime
    end: datetime
    sync_day: int
    deprecated_id: str | None = None
    problems: list[str] = field(default_factory=list)
    look_alike: str | None = None


def working_days(round_name: str) -> list[datetime]:
    spec = programme()["rounds"][round_name]
    day = datetime.combine(spec["start"], datetime.min.time(), EAT)
    days = []
    while len(days) < spec["days"]:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def _uuid(rng: np.random.Generator) -> str:
    return f"uuid:{uuid.UUID(bytes=rng.bytes(16), version=4)}"


def _pick(present: np.ndarray, names: list[tuple[str, str]], domain: str) -> list[str]:
    return [i for flag, (d, i) in zip(present, names, strict=True) if d == domain and flag]


def error_multipliers(retrained: set[str]) -> dict[str, float]:
    """The first enumerator in each region is weaker. Retraining after the baseline lowers the rate."""
    p = programme()["problems"]
    out = {}
    for e in enumerators():
        weak = int(e["id"][-1]) <= p["weak_enumerators_per_region"]
        out[e["id"]] = (p["weak_multiplier"] if weak else 1.0) * (
            p["retraining_multiplier"] if e["id"] in retrained else 1.0
        )
    return out


def programme_log() -> list[dict]:
    """The programme's own records: kits delivered and supervision visits, for supported facilities."""
    p = programme()
    rng = np.random.default_rng([p["seed"], 5])
    first, rows = datetime(2026, 4, 1, tzinfo=EAT), []
    for f in m.build().facilities:
        if f["arm"] != "intervention":
            continue
        if rng.random() < 0.93:
            day = first + timedelta(days=int(rng.integers(0, 90)))
            rows.append({"activity_date": day.date().isoformat(), "facility_id": f["facility_id"], "activity": "kit_delivered"})
        for month in range(4, 10):
            if rng.random() < 0.62:
                day = datetime(2026, month, int(rng.integers(1, 28)))
                rows.append({"activity_date": day.date().isoformat(), "facility_id": f["facility_id"], "activity": "supervision_visit"})
    return sorted(rows, key=lambda r: (r["activity_date"], r["facility_id"], r["activity"]))


def generate(round_name: str, retrained: set[str] | None = None) -> tuple[list[dict], dict]:
    p = programme()
    round_index = list(p["rounds"]).index(round_name)
    rng = np.random.default_rng([p["seed"], 6, round_index])
    model = m.build()
    drawn = m.draw_items(model, round_index)
    position = {f["facility_id"]: k for k, f in enumerate(model.facilities)}
    rates, mult = p["problems"], error_multipliers(retrained or set())
    days = working_days(round_name)
    log = programme_log()
    kits = {r["facility_id"] for r in log if r["activity"] == "kit_delivered"}
    visits = {}
    for r in log:
        if r["activity"] == "supervision_visit" and r["activity_date"] >= "2026-07-01":
            visits[r["facility_id"]] = visits.get(r["facility_id"], 0) + 1

    panel = read_sample()
    if round_index == 1:
        panel = [f for f in panel if rng.random() >= p["field"]["attrition_rate"]]
    attrited = sorted({f["facility_id"] for f in read_sample()} - {f["facility_id"] for f in panel})

    # Each region's facilities go to its enumerators in turn, spread over the field days.
    schedule = []
    for region in p["regions"]:
        local = [f for f in panel if f["region"] == region]
        team = [e["id"] for e in enumerators() if e["region"] == region]
        order = rng.permutation(len(local))
        for slot, k in enumerate(order):
            schedule.append((local[k], team[slot % len(team)], slot // len(team)))

    submissions: list[Submission] = []
    events: list[dict] = []
    refused = []
    v1, v2 = versions()[0]["version"], versions()[1]["version"]
    switch = p["field"]["second_form_version_from_day"] if round_index == 1 else 10**6
    for facility, enumerator, turn in schedule:
        day_no = turn * len(days) // 20 if turn < 20 else len(days) - 1
        begin = days[day_no] + timedelta(hours=8, minutes=30 + 190 * (turn % 2) + int(rng.integers(0, 45)))
        median = {"hc2": 36, "hc3": 46, "hc4": 58}[facility["facility_type"]]
        minutes = float(median * np.exp(rng.normal(0, 0.27)))
        # One tablet per region updates the form two days late, so both versions arrive side by side.
        late = 2 if enumerator.endswith("4") else 0
        version = v2 if day_no + 1 >= switch + late else v1
        answers, staff = _answers(rng, facility, enumerator, round_name, drawn[position[facility["facility_id"]]], model.item_names, kits, visits)
        s = Submission(_uuid(rng), facility["facility_id"], enumerator, version, answers, staff, begin, begin, day_no)
        s.sync_day = day_no + int(rng.choice(p["field"]["sync_lag_days"]))
        if rng.random() < p["field"]["refusal_rate"]:
            minutes = float(rng.uniform(3, 8))
            _refuse(s)
            refused.append(facility["facility_id"])
        else:
            minutes = _seed_problems(rng, s, facility, rates, mult[enumerator], round_name, minutes)
            if not s.problems and rng.random() < rates["look_alike"]:
                minutes = _look_alike(rng, s, facility, minutes)
        s.end = begin + timedelta(minutes=minutes)
        submissions.append(s)
        if s.answers["consent"] == "yes" and rng.random() < rates["duplicate"] * mult[enumerator]:
            submissions.append(_duplicate(rng, s))

    truth_rows, field_log = [], []
    for s in submissions:
        events.append({"day": s.sync_day, "kind": "submit", "instance_id": s.instance_id, "xml": to_xml(s)})
        # The tablet's own sync log: when each record left the field, on the survey calendar.
        sent = days[min(s.sync_day, len(days) - 1)] + timedelta(days=max(0, s.sync_day - len(days) + 1), hours=18)
        field_log.append({"instance_id": s.instance_id, "synced_at": max(sent, s.end).isoformat()})
        if s.look_alike == "correction":
            # An honest correction: one item was ticked by mistake and is taken out the next day.
            edited = copy.deepcopy(s)
            edited.deprecated_id, edited.instance_id = s.instance_id, _uuid(rng)
            edited.answers["precautions"] = edited.answers["precautions"][:-1]
            events.append(
                {"day": s.sync_day + 1, "kind": "edit", "instance_id": edited.instance_id,
                 "root_id": s.instance_id, "xml": to_xml(edited)}
            )
        elif s.answers["consent"] == "yes" and rng.random() < rates["late_edit"] * mult[s.enumerator_id]:
            edited = _inflate(rng, s)
            s.problems.append("late_edit")
            events.append(
                {"day": s.sync_day + int(rng.integers(2, 5)), "kind": "edit", "instance_id": edited.instance_id,
                 "root_id": s.instance_id, "xml": to_xml(edited)}
            )
        elif rng.random() < 0.03:
            # A harmless edit: the enumerator adds a remark. It should not be flagged.
            edited = copy.deepcopy(s)
            edited.deprecated_id, edited.instance_id = s.instance_id, _uuid(rng)
            edited.answers["remarks"] = "Remark added after the visit (synthetic)"
            events.append(
                {"day": s.sync_day + 1, "kind": "edit", "instance_id": edited.instance_id,
                 "root_id": s.instance_id, "xml": to_xml(edited)}
            )
        truth_rows.append(
            {"instance_id": s.instance_id, "facility_id": s.facility_id, "enumerator_id": s.enumerator_id,
             "problems": sorted(set(s.problems)), "look_alike": s.look_alike}
        )
    # Two test records that a supervisor sends on day one and deletes a day later.
    tests = []
    for k in range(2):
        t = copy.deepcopy(submissions[k])
        t.instance_id, t.problems, t.answers["remarks"] = _uuid(rng), [], "TEST RECORD, please delete"
        events.append({"day": 0, "kind": "submit", "instance_id": t.instance_id, "xml": to_xml(t)})
        events.append({"day": 1, "kind": "delete", "instance_id": t.instance_id})
        tests.append(t.instance_id)
    if round_index == 1:
        events.append({"day": switch - 1, "kind": "publish", "version": v2})
    order = {"publish": 0, "submit": 1, "edit": 2, "delete": 3}
    events.sort(key=lambda e: (e["day"], order[e["kind"]], e.get("instance_id", "")))

    probabilities = model.probabilities(round_index)
    truth = {
        "round": round_name,
        "submissions": truth_rows,
        "test_records": tests,
        "attrited_facilities": attrited,
        "refused_facilities": sorted(refused),
        "enumerator_multipliers": mult,
        "true_index": {
            f["facility_id"]: round(float(v), 4)
            for f, v in zip(model.facilities, m.expected_index(drawn.astype(float), model.item_names), strict=True)
        },
    }
    if round_index == 1:
        treated = model.treated == 1
        untreated_world = model.expected_index(model.probabilities(1, np.zeros_like(model.treated)))
        effect = model.expected_index(probabilities) - untreated_world
        truth["injected_effect"] = {
            "estimand": "average effect on the readiness index over all supported facilities in the frame",
            "att_points": round(float(effect[treated].mean()), 4),
            "att_by_domain": {
                d: round(
                    float(
                        100 * (probabilities - model.probabilities(1, np.zeros_like(model.treated)))[treated][
                            :, [x == d for x, _ in model.item_names]
                        ].mean()
                    ), 4)
                for d in m.DOMAINS
            },
        }
    return events, truth | {"field_log": field_log}


def _answers(rng, facility, enumerator, round_name, present, names, kits, visits) -> tuple[dict, list[dict]]:
    ftype = facility["facility_type"]
    staff_total = int(rng.integers(*{"hc2": (2, 8), "hc3": (8, 22), "hc4": (22, 60)}[ftype]))
    functional = _pick(present, names, "equipment")
    broken = [i for i in items()["equipment"]["items"] if i not in functional and rng.random() < 0.18]
    lon, lat = _shift(rng, facility["lon"], facility["lat"], 0, 60)
    a = {
        "survey_round": round_name, "enumerator_id": enumerator, "region": facility["region"].lower(),
        "district": facility["district_code"], "facility": facility["facility_id"], "facility_type": ftype,
        "gps": f"{lat:.6f} {lon:.6f} {rng.uniform(1000, 1400):.1f} {rng.uniform(3, 12):.1f}",
        "consent": "yes",
        "respondent_name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
        "respondent_phone": f"0{int(rng.integers(0, 10**9)):09d}",
        "catchment_population": int(np.exp(rng.normal({"hc2": 8.5, "hc3": 9.5, "hc4": 10.6}[ftype], 0.3))),
        "outpatient_visits_last_month": int(np.exp(rng.normal({"hc2": 6.0, "hc3": 6.9, "hc4": 7.6}[ftype], 0.3))),
        "staff_total": staff_total,
        "staff_present": int(rng.binomial(staff_total, 0.75)),
        "equipment_available": functional + broken,
        "equipment_functional": functional,
        "supervision_visits_last_quarter": int(rng.binomial(2, 0.25)),
        "remarks": "",
    }
    for domain in ("amenities", "precautions", "diagnostics", "medicines"):
        a[domain] = _pick(present, names, domain)
    if round_name == "endline":
        a["kit_received"] = "yes" if facility["facility_id"] in kits else "no"
        if a["kit_received"] == "yes":
            a["kit_condition"] = str(rng.choice(["complete", "partial", "unused"], p=[0.78, 0.17, 0.05]))
        if facility["arm"] == "intervention":
            a["supervision_visits_last_quarter"] = visits.get(facility["facility_id"], 0)
    staff = [
        {"cadre": str(rng.choice(CADRES)), "years_of_service": int(rng.integers(0, 30)),
         "trained_last_2_years": "yes" if rng.random() < 0.45 else "no"}
        for _ in range(int(rng.integers(1, 4)))
    ]
    return a, staff


def _shift(rng, lon: float, lat: float, low_m: float, high_m: float) -> tuple[float, float]:
    x, y = boundaries.to_utm(lon, lat)
    angle, dist = rng.uniform(0, 2 * np.pi), rng.uniform(low_m, high_m)
    return boundaries.to_lonlat(x + dist * np.cos(angle), y + dist * np.sin(angle))


def _refuse(s: Submission) -> None:
    keep = {"survey_round", "enumerator_id", "region", "district", "facility", "facility_type", "gps"}
    s.answers = {k: v for k, v in s.answers.items() if k in keep} | {"consent": "no", "remarks": ""}
    s.staff = []


def _seed_problems(rng, s: Submission, facility: dict, rates: dict, k: float, round_name: str, minutes: float) -> float:
    a = s.answers
    if rng.random() < rates["speeder"] * k:
        s.problems.append("speeder")
        minutes = float(rng.uniform(5, 19))
    if rng.random() < rates["out_of_range"] * k:
        s.problems.append("out_of_range")
        name = str(rng.choice(["catchment_population", "outpatient_visits_last_month", "staff_total"]))
        a[name] = a[name] * int(rng.choice([10, 100]))  # a slipped decimal or extra zeros
    if rng.random() < rates["gps_displaced"] * k:
        s.problems.append("gps_displaced")
        lon, lat = _shift(rng, facility["lon"], facility["lat"], 15_000, 90_000)
        a["gps"] = f"{lat:.6f} {lon:.6f} 1100.0 9.0"
    if rng.random() < rates["logic_break"] * k:
        s.problems.append("logic_break")
        missing = [i for i in items()["equipment"]["items"] if i not in a["equipment_available"]]
        kind = rng.choice(["staff", "equipment", "kit"])
        if kind == "equipment" and missing:
            a["equipment_functional"] = a["equipment_functional"] + [str(rng.choice(missing))]
        elif kind == "kit" and round_name == "baseline":
            a["kit_received"], a["kit_condition"] = "yes", "complete"
        else:
            a["staff_present"] = a["staff_total"] + int(rng.integers(1, 6))
    for name in OPTIONAL:
        if rng.random() < rates["missing_optional"] * k and "out_of_range" not in s.problems:
            a[name] = ""
    return minutes


def _look_alike(rng, s: Submission, facility: dict, minutes: float) -> float:
    """Honest records that a check may still flag: the cost of a false alarm is a supervisor's call."""
    s.look_alike = str(rng.choice(["quick_visit", "busy_facility", "weak_gps_fix", "correction"]))
    if s.look_alike == "quick_visit":
        minutes = float(rng.uniform(13, 21))
    elif s.look_alike == "busy_facility" and s.answers["outpatient_visits_last_month"] != "":
        s.answers["outpatient_visits_last_month"] *= int(rng.integers(4, 8))
    elif s.look_alike == "weak_gps_fix":
        lon, lat = _shift(rng, facility["lon"], facility["lat"], 2_000, 12_000)
        s.answers["gps"] = f"{lat:.6f} {lon:.6f} 1100.0 95.0"
    return minutes


def _duplicate(rng, s: Submission) -> Submission:
    d = copy.deepcopy(s)
    d.instance_id, d.problems, d.look_alike = _uuid(rng), ["duplicate"], None
    d.start = s.start + timedelta(days=int(rng.integers(0, 3)), hours=2)
    d.end = d.start + (s.end - s.start) * float(rng.uniform(0.9, 1.2))
    d.sync_day = s.sync_day + (d.start.date() - s.start.date()).days
    if "speeder" in s.problems:
        d.problems.append("speeder")
    for carried in ("out_of_range", "gps_displaced", "logic_break"):
        if carried in s.problems:
            d.problems.append(carried)
    return d


def _inflate(rng, s: Submission) -> Submission:
    """A late edit that adds items nobody saw during the visit."""
    e = copy.deepcopy(s)
    e.deprecated_id, e.instance_id = s.instance_id, _uuid(rng)
    for domain in ("medicines", "precautions"):
        absent = [i for i in items()[domain]["items"] if i not in e.answers[domain]]
        extra = rng.permutation(absent)[: int(rng.integers(1, 4))]
        e.answers[domain] = e.answers[domain] + [str(x) for x in extra]
    return e


def _template(version: str) -> etree._Element:
    file = next(v["file"] for v in versions() if v["version"] == version)
    tree = etree.parse(str((ROOT / "forms" / file).with_suffix(".xml")))
    return tree.xpath("//*[local-name()='instance'][1]/*")[0]


_CACHE: dict[str, etree._Element] = {}


def to_xml(s: Submission) -> str:
    """Fill the form's own primary instance, so the XML always has the published structure."""
    if s.version not in _CACHE:
        _CACHE[s.version] = _template(s.version)
    root = copy.deepcopy(_CACHE[s.version])
    renames = next(v.get("renames", {}) for v in versions() if v["version"] == s.version)
    values = {renames.get(k, k): v for k, v in s.answers.items()}
    values |= {"start": s.start.isoformat(timespec="milliseconds"), "end": s.end.isoformat(timespec="milliseconds"),
               "today": s.start.date().isoformat(), "deviceid": f"tablet-{s.enumerator_id}"}
    values |= _device_scores(s)
    ns = {"x": etree.QName(root).namespace}
    staff_nodes = root.findall("x:staff", ns)
    anchor = staff_nodes[0]
    for worker in s.staff:
        node = copy.deepcopy(staff_nodes[0])
        for child in node:
            child.text = str(worker[etree.QName(child).localname])
        for attr in list(node.attrib):
            del node.attrib[attr]
        anchor.addnext(node)
        anchor = node
    for node in staff_nodes:
        root.remove(node)
    for node in list(root.iter()):
        name = etree.QName(node).localname
        if len(node) or name in ("cadre", "years_of_service", "trained_last_2_years"):
            continue
        if name == "instanceID":
            node.text = s.instance_id
            if s.deprecated_id:
                dep = etree.SubElement(node.getparent(), etree.QName(etree.QName(node).namespace, "deprecatedID"))
                dep.text = s.deprecated_id
        elif name == "instanceName":
            node.text = f"{s.facility_id}-{s.answers['survey_round']}"
        elif name in values:
            v = values[name]
            node.text = " ".join(v) if isinstance(v, list) and v else "none" if isinstance(v, list) else str(v)
        else:
            node.text = None
    return etree.tostring(root, encoding="unicode")


def _device_scores(s: Submission) -> dict:
    if s.answers["consent"] != "yes":
        return {}
    measured = {d: s.answers["equipment_functional" if d == "equipment" else d] for d in m.DOMAINS}
    scores = {d: 100 * len(v) / len(items()[d]["items"]) for d, v in measured.items()}
    return {f"score_{d}": round(v, 6) for d, v in scores.items()} | {
        "readiness_index_device": round(sum(scores.values()) / len(scores), 1)
    }


def write(round_name: str, retrained: set[str] | None = None) -> dict:
    """Write the event stream and the truth. The endline needs the pre-analysis plan to exist first."""
    manifest: dict = {"round": round_name, "form": FORM_ID}
    if round_name == "endline":
        if not PRE_ANALYSIS_PLAN.exists():
            raise SystemExit("docs/merl/pre-analysis-plan.md must exist before the endline is generated.")
        manifest["pre_analysis_plan_sha256"] = hashlib.sha256(PRE_ANALYSIS_PLAN.read_bytes()).hexdigest()
    events, truth = generate(round_name, retrained)
    folder = SYNTHETIC / round_name
    folder.mkdir(parents=True, exist_ok=True)
    TRUTH.mkdir(parents=True, exist_ok=True)
    (folder / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    (folder / "field_log.json").write_text(json.dumps(truth.pop("field_log")))
    (TRUTH / f"{round_name}.json").write_text(json.dumps(truth, indent=1))
    kinds = {k: sum(e["kind"] == k for e in events) for k in ("submit", "edit", "delete", "publish")}
    seeded = {}
    for r in truth["submissions"]:
        for problem in r["problems"]:
            seeded[problem] = seeded.get(problem, 0) + 1
    manifest |= {"events": kinds, "seeded_problems": seeded, "retrained": sorted(retrained or [])}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest

