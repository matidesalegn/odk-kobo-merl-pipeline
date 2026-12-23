"""The daily high-frequency check report, one HTML file per round for the field supervisor."""

from __future__ import annotations

from html import escape

import pandas as pd

from merl import store
from merl.config import RUN
from merl.quality.hfc import rules

FOLDER = RUN / "reports"
STYLE = """body{font:15px/1.5 system-ui,sans-serif;max-width:1080px;margin:32px auto;padding:0 20px;color:#1d2733}
h1{font-size:24px}h2{font-size:18px;margin-top:32px}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{border-bottom:1px solid #d9dfe5;padding:6px 8px;text-align:right}th:first-child,td:first-child{text-align:left}
td.text{text-align:left}td.hot{background:#f7d9cf;font-weight:600}.note{color:#52606d}"""


def daily(con) -> pd.DataFrame:
    """Submissions and flags by day and enumerator."""
    return con.execute(
        """
        select s.survey_round, cast(s.started_at as date) as field_day, s.enumerator_id, count(distinct s.instance_id) as submissions,
               count(distinct f.instance_id) as flagged, count(f.check_name) as flags,
               round(median(date_diff('second', s.started_at, s.ended_at)) / 60.0, 1) as median_minutes
        from silver.submissions s left join quality.hfc_flags f using (source, instance_id)
        where s.deleted_at is null and s.source = 'odk_central'
        group by all order by 1, 2, 3
        """
    ).df()


def _table(df: pd.DataFrame, hot=None, text: tuple[str, ...] = ()) -> str:
    head = "".join(f"<th>{escape(str(c))}</th>" for c in df.columns)
    body = []
    for row in df.to_dict("records"):
        cells = []
        for c, v in row.items():
            css = "text" if c in text else "hot" if hot and hot(c, v) else ""
            shown = "" if v is None or v != v else f"{v:.0f}" if isinstance(v, float) and v == int(v) else str(v)
            cells.append(f'<td class="{css}">{escape(shown)}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><tr>{head}</tr>{''.join(body)}</table>"


def write() -> list[str]:
    FOLDER.mkdir(parents=True, exist_ok=True)
    paths = []
    with store.connect(read_only=True) as con:
        days = daily(con)
        flags = con.execute(
            """select s.survey_round, s.enumerator_id, cast(s.started_at as date) as field_day, s.facility_id, f.check_name, f.detail
               from quality.hfc_flags f join silver.submissions s using (source, instance_id)
               where s.source = 'odk_central' and s.deleted_at is null order by 3 desc, 2, 4"""
        ).df()
        people = con.execute("select * from quality.enumerator_flags order by 1, 2").df()
    labels = {k: v["label"] for k, v in (rules()["checks"] | rules()["enumerator_checks"]).items()}
    for round_name, g in days.groupby("survey_round"):
        by_day = g.groupby("field_day")[["submissions", "flagged", "flags"]].sum().reset_index()
        by_day["field_day"] = by_day["field_day"].astype(str).str[:10]
        by_day["flagged %"] = (100 * by_day["flagged"] / by_day["submissions"]).round(0)
        who = g.groupby("enumerator_id")[["submissions", "flagged"]].sum().reset_index()
        mine = flags[flags["survey_round"] == round_name]
        counts = mine.pivot_table(index="enumerator_id", columns="check_name", values="detail", aggfunc="count", fill_value=0)
        who = who.merge(counts, on="enumerator_id", how="left").fillna(0)
        who["flagged %"] = (100 * who["flagged"] / who["submissions"]).round(0)
        limit = 100 * rules()["retraining_flag_rate"]
        notes = people[people["survey_round"] == round_name].assign(check=lambda d: d["check_name"].map(labels))
        detail = mine.assign(field_day=mine["field_day"].astype(str).str[:10], check=mine["check_name"].map(labels))
        html = (
            f"<!doctype html><html lang=en><meta charset=utf-8><title>HFC report, {round_name}</title><style>{STYLE}</style>"
            f"<h1>High-frequency checks, {round_name}</h1><p class=note>Synthetic data. Each flagged record also has the review "
            f"state hasIssues and a comment on ODK Central.</p><h2>By day</h2>{_table(by_day)}"
            f"<h2>By enumerator</h2><p>Shaded: {limit:.0f}% or more of records flagged, which means refresher training.</p>"
            f"{_table(who.rename(columns=labels), hot=lambda c, v, limit=limit: c == 'flagged %' and v >= limit)}"
            f"<h2>Enumerator patterns</h2>{_table(notes[['enumerator_id', 'check', 'detail']], text=('check', 'detail'))}"
            f"<h2>Records to follow up</h2>"
            f"{_table(detail[['field_day', 'enumerator_id', 'facility_id', 'check', 'detail']], text=('enumerator_id', 'facility_id', 'check', 'detail'))}</html>"
        )
        path = FOLDER / f"hfc_{round_name}.html"
        path.write_text(html, encoding="utf-8")
        paths.append(str(path))
    return paths
