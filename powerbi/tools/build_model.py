"""Generate the Power BI semantic model (TMDL) from config/indicators.yaml and one table list.

    uv run python powerbi/tools/build_model.py

The model reads the small CSV files in exports/ through the DataBaseUrl and DataFolder parameters. Every measure that
belongs to an indicator is written from the indicator list, so a new indicator needs no new DAX.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

import yaml

from merl.boundaries import all_shapes, district_shapes
from merl.config import programme

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "powerbi" / "Merl.SemanticModel"
NAME = "MERL Facility Readiness (synthetic)"
# Power BI tests the site address on its own when it saves the credentials, and a GitHub folder answers 404
DATA_URL = "https://raw.githubusercontent.com"
DATA_FOLDER = "matidesalegn/odk-kobo-merl-pipeline/main/exports/"
SPACE = uuid.UUID("6f1f6f0e-3f0b-4b57-9a57-3a5b8f7f3f10")

# table: (description, file, group, [(column, source column, type, options)])
# options: k = key, hidden   h = hidden   s:<column> = sort by
D, F = "Dimensions", "Facts"
TABLES: dict[str, tuple[str, str, str, list[tuple[str, str, str, str]]]] = {
    "Indicators": ("One row per indicator, from config/indicators.yaml.", "indicators", D, [
        ("Indicator Code", "indicator_code", "string", "k"), ("Indicator", "indicator_name", "string", "s:Sort Order"), ("Level", "level", "string", ""),
        ("Unit", "unit", "string", ""), ("Kind", "kind", "string", "h"), ("Scope", "scope", "string", ""),
        ("Definition", "definition", "string", ""), ("Sort Order", "sort_order", "int64", "h")]),
    "Rounds": ("Survey rounds in order.", "rounds", D, [
        ("Survey Round", "survey_round", "string", "k"), ("Round", "round_label", "string", "s:Round Order"), ("Round Order", "round_order", "int64", "h")]),
    "Regions": ("Regions. The row-level security roles filter this table.", "regions", D, [("Region", "region", "string", "K")]),
    "Study Groups": ("Intervention and comparison districts.", "", D, [("Study Group", "study_group", "string", "K")]),
    "Districts": ("Districts with real boundaries and fictional results.", "districts", D, [
        ("District Code", "district_code", "string", "k"), ("District", "district", "string", ""), ("District Region", "region", "string", "h"),
        ("District Study Group", "study_group", "string", "h")]),
    "Facility Types": ("Health centre levels.", "facility_types", D, [
        ("Facility Type Code", "facility_type", "string", "k"), ("Facility Type", "facility_type_label", "string", "s:Type Order"), ("Type Order", "sort_order", "int64", "h")]),
    "Checks": ("High-frequency checks and the data quality standard each one serves.", "checks", D, [
        ("Check Code", "check_name", "string", "k"), ("Check", "check_label", "string", ""), ("Check Standard", "standard", "string", ""), ("Rule", "rule", "string", "")]),
    "Enumerators": ("Enumerators (fictional codes) and whether they had refresher training after the baseline.", "enumerators", D, [
        ("Enumerator", "enumerator_id", "string", "K"), ("Enumerator Region", "region", "string", "h"), ("Retrained", "retrained", "boolean", "")]),
    "District Results": ("Weighted sums by round, district and outcome indicator. Numerator and denominator, so totals roll up correctly.", "results_by_district", F, [
        ("Survey Round", "survey_round", "string", "h"), ("District Code", "district_code", "string", "h"), ("Indicator Code", "indicator_code", "string", "h"),
        ("Facilities", "facilities", "int64", "h"), ("Weight", "weight", "double", "h"), ("Weighted Sum", "weighted_sum", "double", "h")]),
    "Type Results": ("Weighted sums by round, region, study group, facility type and outcome indicator.", "results_by_type", F, [
        ("Survey Round", "survey_round", "string", "h"), ("Region", "region", "string", "h"), ("Study Group", "study_group", "string", "h"),
        ("Facility Type Code", "facility_type", "string", "h"), ("Indicator Code", "indicator_code", "string", "h"),
        ("Facilities", "facilities", "int64", "h"), ("Weight", "weight", "double", "h"), ("Weighted Sum", "weighted_sum", "double", "h")]),
    "Domain Results": ("Weighted sums of the five readiness domains by round and district.", "domains_by_district", F, [
        ("Survey Round", "survey_round", "string", "h"), ("District Code", "district_code", "string", "h"), ("Domain", "domain", "string", "cap"),
        ("Facilities", "facilities", "int64", "h"), ("Weight", "weight", "double", "h"), ("Weighted Sum", "weighted_sum", "double", "h")]),
    "Output Counts": ("Counts for the output indicators by round and district.", "output_counts", F, [
        ("Survey Round", "survey_round", "string", "h"), ("District Code", "district_code", "string", "h"), ("Indicator Code", "indicator_code", "string", "h"),
        ("Count", "value", "int64", "h")]),
    "Tracking Table": ("The indicator tracking table: target, actual and margin of error as the pipeline computed them.", "itt", F, [
        ("Indicator Code", "indicator_code", "string", "h"), ("Survey Round", "survey_round", "string", "h"), ("Target", "target", "double", "h"),
        ("Pipeline Actual", "actual", "double", "h"), ("Pipeline Margin", "margin_of_error", "double", "h")]),
    "HFC Flags": ("Flagged records by field day, enumerator and check.", "hfc_daily", F, [
        ("Field Day", "field_day", "dateTime", "h"), ("Survey Round", "survey_round", "string", "h"), ("Enumerator", "enumerator_id", "string", "h"),
        ("Check Code", "check_name", "string", "h"), ("Flagged", "flagged", "int64", "h")]),
    "Enumerator Days": ("Submissions and flagged submissions by field day and enumerator.", "enumerator_days", F, [
        ("Field Day", "field_day", "dateTime", "h"), ("Survey Round", "survey_round", "string", "h"), ("Enumerator", "enumerator_id", "string", "h"),
        ("Submissions", "submissions", "int64", "h"), ("Flagged Submissions", "flagged_submissions", "int64", "h")]),
    "Check Scores": ("Flags against the problems the generator seeded, by round and check.", "hfc_scores", F, [
        ("Survey Round", "survey_round", "string", "h"), ("Check Code", "check_name", "string", "h"), ("Seeded", "seeded", "int64", "h"),
        ("Flagged", "flagged", "int64", "h"), ("True Positive", "true_positive", "int64", "h")]),
    "DQA Results": ("Data quality assessment by round and metric.", "dqa", F, [
        ("Survey Round", "survey_round", "string", "h"), ("Standard", "standard", "string", ""), ("Metric", "label", "string", ""),
        ("Value", "value", "double", "h"), ("Unit", "unit", "string", ""), ("Limit", "target", "double", "h"), ("Direction", "direction", "string", ""), ("Met", "met", "boolean", "h")]),
    "Evaluation Effects": ("Difference-in-differences estimates from the pre-analysis plan. Not filtered by the other tables.", "evaluation_effects", F, [
        ("Analysis", "analysis", "string", "cap"), ("Outcome Code", "outcome", "string", "h"), ("Outcome", "label", "string", ""), ("Estimate", "estimate", "double", "h"),
        ("Low", "ci_low", "double", "h"), ("High", "ci_high", "double", "h"), ("P Value", "p_value", "double", "h"), ("Injected", "injected", "double", "h")]),
    "Pre-programme Trend": ("Difference between the groups in the routine assessments before the programme, against 2025.", "evaluation_event_study", F, [
        ("Assessment Year", "assessment_year", "int64", ""), ("Difference", "difference", "double", "h"), ("Low", "ci_low", "double", "h"), ("High", "ci_high", "double", "h")]),
    "Research Shares": ("Share of the variation in the index that each domain explains.", "evaluation_research", F, [
        ("Domain", "domain", "string", "cap"), ("Share", "share", "double", "h")]),
    "Action Tracker": ("Findings and what the programme decided.", "action_tracker", F, [
        ("Action", "action_id", "string", ""), ("Finding", "finding", "string", ""), ("Decision", "decision", "string", ""), ("Owner", "owner", "string", ""),
        ("Due", "due_on", "dateTime", ""), ("Status", "status", "string", "")]),
    "Run Info": ("When the pipeline wrote the files.", "run_info", F, [("Run Date", "run_date", "string", "h")]),
}

RELATIONSHIPS = [
    ("Districts", "District Region", "Regions", "Region"), ("Districts", "District Study Group", "Study Groups", "Study Group"),
    ("Enumerators", "Enumerator Region", "Regions", "Region"),
    *[(t, "Survey Round", "Rounds", "Survey Round") for t in ("District Results", "Type Results", "Domain Results", "Output Counts", "Tracking Table",
                                                               "HFC Flags", "Enumerator Days", "Check Scores", "DQA Results")],
    *[(t, "District Code", "Districts", "District Code") for t in ("District Results", "Domain Results", "Output Counts")],
    *[(t, "Indicator Code", "Indicators", "Indicator Code") for t in ("District Results", "Type Results", "Output Counts", "Tracking Table")],
    ("Type Results", "Region", "Regions", "Region"), ("Type Results", "Study Group", "Study Groups", "Study Group"),
    ("Type Results", "Facility Type Code", "Facility Types", "Facility Type Code"),
    ("HFC Flags", "Check Code", "Checks", "Check Code"), ("Check Scores", "Check Code", "Checks", "Check Code"),
    ("HFC Flags", "Enumerator", "Enumerators", "Enumerator"), ("Enumerator Days", "Enumerator", "Enumerators", "Enumerator"),
    ("HFC Flags", "Field Day", "Date", "Date"), ("Enumerator Days", "Field Day", "Date", "Date"),
]

M_TYPE = {"string": "type text", "int64": "Int64.Type", "double": "type number", "dateTime": "type date", "boolean": "type logical"}


def q(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


def dax_table(name: str) -> str:
    return "'" + name + "'" if name == "Date" or not re.fullmatch(r"[A-Za-z]+", name) else name


def block(text: str, tabs: int) -> str:
    return "\n".join("\t" * tabs + line if line.strip() else "" for line in text.strip("\n").split("\n"))


def m_query(file: str, columns: list[tuple[str, str, str, str]]) -> str:
    chosen = ", ".join(f'"{c[1]}"' for c in columns)
    types = ", ".join(f'{{"{c[1]}", {M_TYPE[c[2]]}}}' for c in columns)
    names = ", ".join(f'{{"{c[1]}", "{c[0]}"}}' for c in columns)
    steps = [
        f'Source = fnReadExport("{file}")',
        f"Chosen = Table.SelectColumns(Source, {{{chosen}}})",
        f'Typed = Table.TransformColumnTypes(Chosen, {{{types}}}, "en-US")',
    ]
    last = "Typed"
    if file == "hfc_scores":
        steps.append('Single = Table.SelectRows(Typed, each [check_name] <> "all_checks")')
        last = "Single"
    capital = [c[1] for c in columns if c[3] == "cap"]
    if capital:
        steps.append(f"Capital = Table.TransformColumns({last}, {{" + ", ".join(f'{{"{c}", Text.Proper, type text}}' for c in capital) + "})")
        last = "Capital"
    steps.append(f"Renamed = Table.RenameColumns({last}, {{{names}}})")
    return "let\n\t" + ",\n\t".join(steps) + "\nin\n\tRenamed"


def table_tmdl(name: str) -> str:
    description, file, group, columns = TABLES[name]
    out = [f"/// {description}", f"table {q(name)}", ""]
    for column, _, kind, options in columns:
        out.append(f"\tcolumn {q(column)}")
        out.append(f"\t\tdataType: {kind}")
        if options in ("k", "h"):
            out.append("\t\tisHidden")
        if options in ("k", "K"):
            out.append("\t\tisKey")
        if kind == "int64":
            out.append("\t\tformatString: 0")
        elif kind == "double":
            out.append("\t\tformatString: 0.0")
        elif kind == "dateTime":  # a visible date is written so that nobody mixes up day and month
            out.append("\t\tformatString: " + ("Short Date" if options == "h" else "d mmm yyyy"))
        out += ["\t\tsummarizeBy: none", f"\t\tsourceColumn: {column}"]
        if options.startswith("s:"):
            out.append(f"\t\tsortByColumn: {q(options[2:])}")
        if kind == "dateTime":
            out += ["", "\t\tannotation UnderlyingDateTimeDataType = Date"]
        out.append("")
    if name == "Study Groups":
        query = 'let\n\tSource = #table(type table [Study Group = text], {{"Intervention"}, {"Comparison"}})\nin\n\tSource'
    else:
        query = m_query(file, columns)
    if name == "Districts":
        out += map_column()
    if name == "Indicators":
        out += short_name_column()
    out += [f"\tpartition {q(name)} = m", "\t\tmode: import", f"\t\tqueryGroup: {group}", "\t\tsource =", block(query, 4), ""]
    return "\n".join(out)


# ---------------------------------------------------------------- the district map, drawn by DAX as SVG
def _project():
    minx = min(g.bounds[0] for _, g in all_shapes())
    miny = min(g.bounds[1] for _, g in all_shapes())
    maxx = max(g.bounds[2] for _, g in all_shapes())
    maxy = max(g.bounds[3] for _, g in all_shapes())
    scale = 380 / max(maxx - minx, maxy - miny)
    return lambda x, y: (round(10 + (x - minx) * scale), round(10 + (maxy - y) * scale))


def svg_path(geom, tolerance: float) -> str:
    to = _project()
    parts = []
    for poly in getattr(geom.simplify(tolerance), "geoms", [geom.simplify(tolerance)]):
        points = [to(x, y) for x, y in poly.exterior.coords]
        points = [p for k, p in enumerate(points) if k == 0 or p != points[k - 1]]
        if len(points) > 3:
            parts.append("M" + "L".join(f"{x} {y}" for x, y in points) + "Z")
    return "".join(parts)


def country_path() -> str:
    from shapely import union_all

    whole = union_all([g.buffer(0.004) for _, g in all_shapes()])
    parts = [p for p in getattr(whole, "geoms", [whole]) if p.area > 0.05]
    return "".join(svg_path(p, 0.04) for p in parts)


def short_name_column() -> list[str]:
    """The short label from config/indicators.yaml, for charts where the full name does not fit."""
    indicators = yaml.safe_load((ROOT / "config" / "indicators.yaml").read_text())["indicators"]
    rows = ",\n".join(f'\t"{i["code"]}", "{i["short"]}"' for i in indicators)
    return ["\t/// Short label of the indicator, for charts.", "\tcolumn 'Short Name' =", block(f"SWITCH (\n\tIndicators[Indicator Code],\n{rows}\n)", 4),
            "\t\tdataType: string", "\t\tsummarizeBy: none", "\t\tsortByColumn: 'Sort Order'", ""]


def label_point(geom, to) -> tuple[int, int]:
    """Baseline of a label at the widest place of a district. The widest place, because a shape can have a narrow neck."""
    from shapely import maximum_inscribed_circle

    parts = getattr(geom, "geoms", [geom])
    circle = max((maximum_inscribed_circle(p, tolerance=0.002) for p in parts), key=lambda line: line.length)
    x, y = to(*circle.coords[0])
    return x, y + 4


def map_column() -> list[str]:
    """Outline and label position of each district, as a calculated column so no extra file is needed."""
    to = _project()
    rows = []
    for d in programme()["districts"]:
        g = district_shapes()[d["code"]]
        x, y = label_point(g, to)
        rows.append(f'"{d["code"]}", "{svg_path(g, 0.02)}"')
        rows[-1] += f" & \"|{x}|{y}\""
    switch = "SWITCH (\n\tDistricts[District Code],\n" + ",\n".join("\t" + r for r in rows) + "\n)"
    return ["\t/// SVG outline of the district, then its label position, split by a bar.", "\tcolumn 'Map Shape' =", block(switch, 4),
            "\t\tdataType: string", "\t\tisHidden", "\t\tsummarizeBy: none", ""]


# ---------------------------------------------------------------- measures
BY_KIND = 'IF ( SELECTEDVALUE ( Indicators[Kind] ) = "count", "#,0", "0.0" )'


def measure(name: str, dax: str, folder: str, doc: str, fmt: str | None = None, image: bool = False) -> str:
    lines = [f"\t/// {doc}"]
    dax = dax.strip("\n")
    lines.append(f"\tmeasure {q(name)} = {dax}" if "\n" not in dax else f"\tmeasure {q(name)} =\n{block(dax, 3)}")
    if fmt and fmt != BY_KIND:
        lines.append(f"\t\tformatString: {fmt}")
    lines.append(f"\t\tdisplayFolder: {folder}")
    if image:
        lines.append("\t\tdataCategory: ImageUrl")
    if fmt == BY_KIND:  # a dynamic format string: counts without decimals, the rest with one
        lines += ["", f"\t\tformatStringDefinition = {fmt}"]
    return "\n".join(lines) + "\n"


def measures(indicators: list[dict]) -> list[str]:
    core, latest = "1 Indicators", "VAR LatestOrder = MAX ( Rounds[Round Order] )"
    out = [
        measure("Output Count", "SUM ( 'Output Counts'[Count] )", core, "Count for an output indicator.", "#,0"),
        measure("Weighted Mean", "DIVIDE ( SUM ( 'District Results'[Weighted Sum] ), SUM ( 'District Results'[Weight] ) )", core,
                "Weighted mean from the stored numerator and denominator, so it is right at every level.", "0.0"),
        measure("Indicator Value", f"""
{latest}
VAR IndicatorKind = SELECTEDVALUE ( Indicators[Kind] )
RETURN
	IF (
		HASONEVALUE ( Indicators[Indicator Code] ),
		CALCULATE (
			IF ( IndicatorKind = "count", [Output Count], [Weighted Mean] ),
			KEEPFILTERS ( Rounds[Round Order] = LatestOrder )
		)
	)""", core, "Value of one indicator in the latest round in the filter. Blank when more than one indicator is in the filter.", BY_KIND),
        measure("Actual", """
VAR IndicatorScope = SELECTEDVALUE ( Indicators[Scope] )
RETURN
	IF (
		IndicatorScope = "supported facilities",
		CALCULATE ( [Indicator Value], KEEPFILTERS ( 'Study Groups'[Study Group] = "Intervention" ) ),
		[Indicator Value]
	)""", core, "Indicator value for the group that the indicator covers: supported facilities, or all sampled ones.", BY_KIND),
        measure("Target", f"""
{latest}
VAR CountForSomeRegions = SELECTEDVALUE ( Indicators[Kind] ) = "count" && COUNTROWS ( Regions ) < {len(programme()["regions"])}
RETURN
	IF (
		HASONEVALUE ( Indicators[Indicator Code] ) && NOT CountForSomeRegions,
		CALCULATE ( SUM ( 'Tracking Table'[Target] ), KEEPFILTERS ( Rounds[Round Order] = LatestOrder ) )
	)""", core, "National target of one indicator for the latest round in the filter. Blank for a count when only some regions are in view, because there are no regional targets.", BY_KIND),
        measure("Baseline Value", "CALCULATE ( [Actual], REMOVEFILTERS ( Rounds ), Rounds[Survey Round] = \"baseline\" )", core,
                "Actual value at baseline, whatever round is selected.", BY_KIND),
        measure("Achievement %", "DIVIDE ( [Actual], [Target] )", core, "Actual divided by target.", "0%"),
        measure("Planned Change Reached %", "IF ( SELECTEDVALUE ( Indicators[Kind] ) <> \"count\", DIVIDE ( [Actual] - [Baseline Value], [Target] - [Baseline Value] ) )", core,
                "Share of the planned change from baseline to target that happened. For outcomes only.", "0%"),
        measure("Margin of Error", f"""
{latest}
RETURN
	IF (
		HASONEVALUE ( Indicators[Indicator Code] ),
		CALCULATE ( SUM ( 'Tracking Table'[Pipeline Margin] ), KEEPFILTERS ( Rounds[Round Order] = LatestOrder ) )
	)""", core, "95% margin of error of the national value, from the pipeline.", "0.0"),
        measure("Target Status", """
SWITCH (
	TRUE (),
	ISBLANK ( [Target] ) || ISBLANK ( [Actual] ), "No target",
	[Actual] >= [Target], "Met",
	[Actual] >= 0.9 * [Target], "Close",
	"Not met"
)""", "8 Labels", "Met, close (within 10%) or not met."),
        measure("Value by Type", f"""
{latest}
RETURN
	IF (
		HASONEVALUE ( Indicators[Indicator Code] ),
		CALCULATE (
			DIVIDE ( SUM ( 'Type Results'[Weighted Sum] ), SUM ( 'Type Results'[Weight] ) ),
			KEEPFILTERS ( Rounds[Round Order] = LatestOrder )
		)
	)""", core, "Outcome value by facility type, region and study group.", "0.0"),
        measure("Facilities Assessed", f"""
{latest}
RETURN
	CALCULATE (
		SUM ( 'District Results'[Facilities] ),
		KEEPFILTERS ( Indicators[Indicator Code] = "OC1" ),
		KEEPFILTERS ( Rounds[Round Order] = LatestOrder )
	)""", core, "Facilities behind the outcome values.", "#,0"),
        measure("Domain Score", f"""
{latest}
RETURN
	CALCULATE (
		DIVIDE ( SUM ( 'Domain Results'[Weighted Sum] ), SUM ( 'Domain Results'[Weight] ) ),
		KEEPFILTERS ( Rounds[Round Order] = LatestOrder )
	)""", core, "Weighted mean score of a readiness domain.", "0.0"),
    ]
    for i in indicators:
        code, name = i["code"], i["name"]
        folder = f"2 By indicator\\{code} {name}"
        fmt = "#,0" if i["kind"] == "count" else "0.0"
        only = lambda base, c=code: f"CALCULATE ( [{base}], REMOVEFILTERS ( Indicators ), Indicators[Indicator Code] = \"{c}\" )"  # noqa: E731
        out += [
            measure(f"{code} Actual", only("Actual"), folder, f"{name}: actual, {i['scope']}.", fmt),
            measure(f"{code} Target", only("Target"), folder, f"{name}: target.", fmt),
            measure(f"{code} Achievement %", only("Achievement %"), folder, f"{name}: actual divided by target.", "0%"),
            measure(f"{code} Card Note", f"""
IF (
	ISBLANK ( [{code} Target] ),
	"No target in this round",
	"Target " & FORMAT ( [{code} Target], "{'#,0' if i['kind'] == 'count' else '0'}" ) & ", " & FORMAT ( [{code} Achievement %], "0%" ) & " reached"
)""", "8 Labels", f"{name}: one line for the card."),
        ]
        if i["baseline_round"]:
            out.append(measure(f"{code} Baseline", only("Baseline Value"), folder, f"{name}: baseline.", fmt))
    quality, evaluation = "3 Data quality", "4 Evaluation"
    first = lambda column, table="Evaluation Effects": (  # noqa: E731
        f"CALCULATE ( MAX ( '{table}'[{column}] ), 'Evaluation Effects'[Analysis] = \"Primary\" )")
    out += [
        measure("Submissions", "SUM ( 'Enumerator Days'[Submissions] )", quality, "Live survey records.", "#,0"),
        measure("Flagged Records", "SUM ( 'Enumerator Days'[Flagged Submissions] )", quality, "Records with one or more flags.", "#,0"),
        measure("Flag Rate %", "DIVIDE ( [Flagged Records], [Submissions] )", quality, "Share of records with a flag.", "0%"),
        measure("Flag Count", "SUM ( 'HFC Flags'[Flagged] )", quality, "Flags by check. One record can have several.", "#,0"),
        measure("Check Precision %", "DIVIDE ( SUM ( 'Check Scores'[True Positive] ), SUM ( 'Check Scores'[Flagged] ) )", quality,
                "Of the flags raised, the share that were seeded problems.", "0%"),
        measure("Check Recall %", "DIVIDE ( SUM ( 'Check Scores'[True Positive] ), SUM ( 'Check Scores'[Seeded] ) )", quality,
                "Of the seeded problems, the share that a check found.", "0%"),
        measure("DQA Value", "IF ( HASONEVALUE ( 'DQA Results'[Metric] ) && HASONEVALUE ( Rounds[Survey Round] ), SUM ( 'DQA Results'[Value] ) )", quality,
                "Result of one data quality metric in one round.", "0.0"),
        measure("DQA Limit", "IF ( HASONEVALUE ( 'DQA Results'[Metric] ), MAX ( 'DQA Results'[Limit] ) )", quality, "Limit set for the metric.", "0.0"),
        measure("DQA Metrics Met", "CALCULATE ( COUNTROWS ( 'DQA Results' ), KEEPFILTERS ( 'DQA Results'[Met] = TRUE () ) )", quality, "Metrics that reached their limit.", "#,0"),
        measure("DQA Metrics", "COUNTROWS ( 'DQA Results' )", quality, "Metrics measured.", "#,0"),
        measure("DQA Result", """
VAR MetCount = [DQA Metrics Met] + 0
RETURN
	IF ( NOT ISBLANK ( [DQA Metrics] ), IF ( HASONEVALUE ( 'DQA Results'[Metric] ) && [DQA Metrics] = 1, IF ( MetCount = 1, "Met", "Not met" ), MetCount & " of " & [DQA Metrics] & " met" ) )""",
                "8 Labels", "Met or not met for one metric, or a count for several."),
        measure("Effect Estimate", first("Estimate"), evaluation, "Difference-in-differences estimate of the effect on the readiness index, in points.", "0.0"),
        measure("Effect Low", first("Low"), evaluation, "Lower end of the 95% confidence interval.", "0.0"),
        measure("Effect High", first("High"), evaluation, "Upper end of the 95% confidence interval.", "0.0"),
        measure("Injected Effect", first("Injected"), evaluation, "The effect that the data generator put in. Known only because the data is synthetic.", "0.0"),
        measure("Outcome Effect", "IF ( HASONEVALUE ( 'Evaluation Effects'[Outcome] ), MAX ( 'Evaluation Effects'[Estimate] ) )", evaluation, "Estimate for one outcome.", "0.0"),
        measure("Outcome Low", "IF ( HASONEVALUE ( 'Evaluation Effects'[Outcome] ), MAX ( 'Evaluation Effects'[Low] ) )", evaluation, "Lower end of its interval.", "0.0"),
        measure("Outcome High", "IF ( HASONEVALUE ( 'Evaluation Effects'[Outcome] ), MAX ( 'Evaluation Effects'[High] ) )", evaluation, "Upper end of its interval.", "0.0"),
        measure("Outcome Injected", "IF ( HASONEVALUE ( 'Evaluation Effects'[Outcome] ), MAX ( 'Evaluation Effects'[Injected] ) )", evaluation, "Injected effect, where the generator defines one.", "0.0"),
        measure("Pre-programme Difference", "SUM ( 'Pre-programme Trend'[Difference] )", evaluation, "Gap between the groups against 2025, before the programme.", "0.0"),
        measure("Variation Share %", "SUM ( 'Research Shares'[Share] )", evaluation, "Share of the variation in the index that a domain explains.", "0%"),
        measure("Simple Difference in Differences", """
VAR GroupChange =
	ADDCOLUMNS (
		VALUES ( 'Study Groups'[Study Group] ),
		"@Change",
			CALCULATE ( [OC1 Group Value], Rounds[Survey Round] = "endline" )
				- CALCULATE ( [OC1 Group Value], Rounds[Survey Round] = "baseline" )
	)
RETURN
	SUMX ( FILTER ( GroupChange, 'Study Groups'[Study Group] = "Intervention" ), [@Change] )
		- SUMX ( FILTER ( GroupChange, 'Study Groups'[Study Group] = "Comparison" ), [@Change] )""", evaluation,
                "Change in supported districts less change in comparison districts, from the totals. The registered estimate uses the facility panel instead.", "0.0"),
        measure("OC1 Group Value", "CALCULATE ( [Indicator Value], REMOVEFILTERS ( Indicators ), Indicators[Indicator Code] = \"OC1\" )", evaluation,
                "Mean readiness index for whichever study group is in the filter.", "0.0"),
        measure("Evaluation Headline", """
"The estimate is " & FORMAT ( [Effect Estimate], "0.0" ) & " points (95% interval " & FORMAT ( [Effect Low], "0.0" ) & " to "
	& FORMAT ( [Effect High], "0.0" ) & "). The generator put in " & FORMAT ( [Injected Effect], "0.0" ) & " points."
""", "8 Labels", "One sentence for the evaluation page."),
        measure("Data As Of", "\"Synthetic data, pipeline run of \" & MAX ( 'Run Info'[Run Date] )", "8 Labels", "Shown in the header of every page."),
        measure("Indicator Definition", "SELECTEDVALUE ( Indicators[Definition], \"Choose one indicator\" )", "8 Labels", "Definition of the selected indicator."),
        measure("Readiness Map", map_measure(), "9 Visuals (SVG)", "Map of the programme districts, coloured by mean readiness index. Drawn as SVG from the district outlines.", image=True),
    ]
    return out


def map_measure() -> str:
    return f"""
VAR Shapes =
	CONCATENATEX (
		Districts,
		VAR ShapeText = Districts[Map Shape]
		VAR Outline = LEFT ( ShapeText, SEARCH ( "|", ShapeText ) - 1 )
		VAR Position = MID ( ShapeText, SEARCH ( "|", ShapeText ) + 1, 20 )
		VAR LabelX = LEFT ( Position, SEARCH ( "|", Position ) - 1 )
		VAR LabelY = MID ( Position, SEARCH ( "|", Position ) + 1, 9 )
		VAR Score = [OC1 Group Value]
		VAR Shade = MIN ( 1, MAX ( 0, DIVIDE ( Score - 50, 25 ) ) )
		VAR Fill =
			IF (
				ISBLANK ( Score ),
				"rgb(226,232,236)",
				"rgb(" & ROUND ( 222 - 202 * Shade, 0 ) & "," & ROUND ( 238 - 168 * Shade, 0 ) & "," & ROUND ( 236 - 146 * Shade, 0 ) & ")"
			)
		VAR Ink = IF ( Shade > 0.5, "white", "rgb(20,50,64)" )
		RETURN
			"<path d='" & Outline & "' fill='" & Fill & "' stroke='white' stroke-width='1'/>"
				& IF (
					NOT ISBLANK ( Score ),
					"<text x='" & LabelX & "' y='" & LabelY & "' text-anchor='middle' font-family='Segoe UI,Arial' font-size='11' font-weight='600' fill='" & Ink & "'>"
						& FORMAT ( Score, "0" ) & "</text>"
				),
		""
	)
RETURN
	"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 400' width='480' height='480'>"
		& "<path d='{country_path()}' fill='rgb(240,243,245)' stroke='rgb(190,200,206)' stroke-width='1'/>"
		& Shapes & "</svg>\"""".replace('</svg>\\"', '</svg>"')


def date_table() -> str:
    query = """let
	Days = List.Dates(#date(2026, 1, 1), 365, #duration(1, 0, 0, 0)),
	Source = Table.FromList(Days, Splitter.SplitByNothing(), type table [Date = date]),
	Month = Table.AddColumn(Source, "Month", each Date.ToText([Date], [Format = "MMM yyyy", Culture = "en-US"]), type text),
	MonthNumber = Table.AddColumn(Month, "Month Number", each Date.Month([Date]), Int64.Type)
in
	MonthNumber"""
    return "\n".join([
        "/// Calendar for 2026, one row per day. Marked as the date table.", "table Date", "\tdataCategory: Time", "",
        "\tcolumn Date", "\t\tdataType: dateTime", "\t\tisKey", "\t\tformatString: Short Date", "\t\tsummarizeBy: none", "\t\tsourceColumn: Date", "",
        "\t\tannotation UnderlyingDateTimeDataType = Date", "",
        "\tcolumn Month", "\t\tdataType: string", "\t\tsummarizeBy: none", "\t\tsourceColumn: Month", "\t\tsortByColumn: 'Month Number'", "",
        "\tcolumn 'Month Number'", "\t\tdataType: int64", "\t\tisHidden", "\t\tformatString: 0", "\t\tsummarizeBy: none", "\t\tsourceColumn: Month Number", "",
        "\tpartition Date = m", "\t\tmode: import", "\t\tqueryGroup: Dimensions", "\t\tsource =", block(query, 4), ""])


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip("\n") + "\n", encoding="utf-8")


def main() -> None:
    indicators = yaml.safe_load((ROOT / "config" / "indicators.yaml").read_text())["indicators"]
    regions = programme()["regions"]
    d = MODEL / "definition"
    write(MODEL / "definition.pbism", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {"qnaEnabled": False}}, indent=2))
    write(MODEL / ".platform", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": NAME}, "config": {"version": "2.0", "logicalId": str(uuid.uuid5(SPACE, "model"))}}, indent=2))
    write(d / "database.tmdl", "database Merl\n\tcompatibilityLevel: 1601")
    names = ["_Measures", *TABLES, "Date"]
    write(d / "model.tmdl", "\n".join([
        "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tdiscourageImplicitMeasures", "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        *[x for k, g in enumerate(("Parameters", "Functions", "Dimensions", "Facts")) for x in (f"queryGroup {g}", "", f"\tannotation PBI_QueryGroupOrder = {k}", "")],
        "annotation __PBI_TimeIntelligenceEnabled = 0", "", 'annotation PBI_ProTooling = ["DevMode","TMDL-Extension"]', "",
        *[f"ref table {q(n)}" for n in names], "", *[f"ref role {q(r + ' region')}" for r in regions]]))
    write(d / "expressions.tmdl", "\n".join([
        "/// Site that holds the exported CSV files. It must answer without a sign-in.",
        f'expression DataBaseUrl = "{DATA_URL}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]', "\tqueryGroup: Parameters", "",
        "/// Folder of the exported CSV files on that site, ending in a slash. Point both at a fork to use other data.",
        f'expression DataFolder = "{DATA_FOLDER}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]', "\tqueryGroup: Parameters", "",
        "/// Reads one exported CSV file. Empty cells become null.", "expression fnReadExport =", block("""(FileName as text) as table =>
	let
		Source = Csv.Document(
			Web.Contents(DataBaseUrl, [RelativePath = DataFolder & FileName & ".csv"]),
			[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
		),
		Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
		Nulls = Table.ReplaceValue(Headers, "", null, Replacer.ReplaceValue, Table.ColumnNames(Headers))
	in
		Nulls""", 2), "\tqueryGroup: Functions", ""]))
    write(d / "relationships.tmdl", "\n".join(
        f"relationship {uuid.uuid5(SPACE, '.'.join(r))}\n\tfromColumn: {q(r[0])}.{q(r[1])}\n\ttoColumn: {q(r[2])}.{q(r[3])}\n" for r in RELATIONSHIPS))
    for name in TABLES:
        write(d / "tables" / f"{name}.tmdl", table_tmdl(name))
    write(d / "tables" / "Date.tmdl", date_table())
    items = measures(indicators)
    write(d / "tables" / "_Measures.tmdl", "\n".join([
        "/// Home of all measures. The indicator measures are generated from config/indicators.yaml.", "table _Measures", "", *items,
        "\tcolumn Placeholder", "\t\tdataType: string", "\t\tisHidden", "\t\tsummarizeBy: none", "\t\tsourceColumn: [Placeholder]", "",
        "\tpartition _Measures = calculated", "\t\tmode: import", '\t\tsource = ROW ( "Placeholder", "" )', ""]))
    for r in regions:
        write(d / "roles" / f"{r} region.tmdl",
              f"/// Sees district, facility type and enumerator results for the {r} region only.\nrole {q(r + ' region')}\n\tmodelPermission: read\n\n"
              f"\ttablePermission Regions = Regions[Region] = \"{r}\"")
    print(f"{len(names)} tables, {len(items)} measures, {len(RELATIONSHIPS)} relationships, {len(regions)} roles")


if __name__ == "__main__":
    main()
