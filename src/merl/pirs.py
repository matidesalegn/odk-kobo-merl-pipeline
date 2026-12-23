"""Write one Performance Indicator Reference Sheet per indicator from config/indicators.yaml."""

from __future__ import annotations

from merl import store
from merl.config import ROOT
from merl.reference import indicators

OUT = ROOT / "docs" / "merl" / "pirs"


def _baselines() -> dict[str, float]:
    df = store.query("select indicator_code, any_value(baseline) b from marts.mart_itt where baseline is not null group by 1")
    return dict(zip(df["indicator_code"], df["b"], strict=True))


def sheet(i: dict, baseline: float | None) -> str:
    unit = "" if i["unit"] == "%" else f" {i['unit']}"
    percent = "%" if i["unit"] == "%" else ""
    show = lambda v: f"{v:,.1f}{percent}{unit}" if i["kind"] != "count" else f"{v:,.0f}{unit}"  # noqa: E731
    targets = ", ".join(f"{k} {show(v)}" for k, v in i["targets"].items())
    base = show(baseline) if baseline is not None else "Not applicable, the programme starts at 0"
    rows = [
        ("Level", i["level"]), ("Definition", i["definition"]), ("Unit", i["unit"]), ("Numerator", i["numerator"]),
        ("Denominator", i["denominator"]), ("Disaggregation", ", ".join(i["disaggregation"])), ("Scope", i["scope"].capitalize()),
        ("Data source", i["source"]), ("Method", i["method"]), ("Frequency", i["frequency"]),
        ("Baseline", f"{base} (synthetic data)" if baseline is not None else base), ("Targets", targets.capitalize()),
        ("DQA notes", i["dqa_notes"]), ("Limitations", i["limitations"]),
    ]
    table = "\n".join(f"| {k} | {v} |" for k, v in rows)
    return (
        f"# {i['code']}: {i['name']}\n\nPerformance Indicator Reference Sheet. Fictional programme, synthetic data.\n"
        f"Generated from `config/indicators.yaml` by `merl pirs`. Edit the YAML, not this page.\n\n| Field | Value |\n| --- | --- |\n{table}\n"
    )


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    baselines = _baselines()
    for i in indicators():
        base = baselines.get(i["code"]) if i["baseline_round"] else None
        (OUT / f"{i['code']}.md").write_text(sheet(i, base), encoding="utf-8")
    index = "\n".join(f"- [{i['code']}: {i['name']}]({i['code']}.md), {i['level'].lower()}" for i in indicators())
    (OUT / "README.md").write_text(f"# Indicator reference sheets\n\n{index}\n", encoding="utf-8")
    return len(indicators())
