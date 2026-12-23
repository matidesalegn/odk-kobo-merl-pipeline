"""Generate the Power BI report (PBIR) from one layout in Python.

    uv run python powerbi/tools/build_report.py

Each page has a 1280 x 720 background drawn as SVG (header band, white panels, panel titles). The
visuals sit inside the panels with no titles of their own.
"""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

import yaml
from build_model import NAME, SPACE
from pbir import (
    BLUE,
    CORAL,
    DEEP,
    DEEP2,
    FONT,
    GREEN,
    INK,
    LINE,
    MUTED,
    PAGE,
    PANEL,
    PLUM,
    SAND,
    SCHEMA,
    TEAL,
    Page,
    categorical_filter,
    col,
    color,
    column_chart,
    container_off,
    line_chart,
    lit,
    meas,
    named_colors,
    proj,
    s,
    slicer,
    table,
    text_card,
    textbox,
    value_card,
    vid,
)  # fmt: skip

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "powerbi" / "Merl.Report"
DEF = REPORT / "definition"
REG = REPORT / "StaticResources" / "RegisteredResources"
DESIGN = ROOT / "powerbi" / "design"
THEME = "ReadinessTheme.json"
ROUND, REGION, GROUP = col("Rounds", "Round"), col("Regions", "Region"), col("Study Groups", "Study Group")
ROUND_COLORS = {"Baseline": SAND, "Endline": TEAL}
GROUP_COLORS = {"Intervention": TEAL, "Comparison": "#A9B8BD"}


def image_table(measure: str, size: int) -> dict:
    """A one-cell table that shows an SVG image measure."""
    return {
        "visualType": "tableEx",
        "query": {"queryState": {"Values": {"projections": [proj(meas(measure), " ")]}}},
        "objects": {
            "grid": [{"properties": {"imageHeight": lit(f"{size}D"), "imageWidth": lit(f"{size}D"), "gridVertical": lit("false"),
                                     "gridHorizontal": lit("false"), "outlineColor": color(PANEL), "rowPadding": lit("0D")}}],
            "columnHeaders": [{"properties": {"fontColor": color(PANEL), "backColor": color(PANEL), "fontSize": lit("6D"), "outline": lit(s("None"))}}],
            "values": [{"properties": {"backColorPrimary": color(PANEL), "backColorSecondary": color(PANEL), "outline": lit(s("None"))}}],
        },
        "visualContainerObjects": container_off(),
        "drillFilterOtherVisuals": True,
    }  # fmt: skip


def header(p: Page) -> None:
    p.add("data-as-of", 800, 20, 460, 24, text_card("Data As Of", 9, "#CFE3E6", "right"))


def round_slicer(value: str = "Endline") -> dict:
    return slicer(ROUND, "Dropdown", "Round", single=(ROUND, value))


def only_outcomes(name: str) -> list[dict]:
    return [categorical_filter(col("Indicators", "Level"), ["Outcome"], name)]


def build_pages(indicators: list[dict]) -> list[Page]:
    pages = []
    outcomes = [i for i in indicators if i["level"] == "Outcome"]
    outputs = [i for i in indicators if i["level"] == "Output"]

    # 1 -------------------------------------------------------------------------------------------
    p = Page("overview", "Programme overview", "targets, actuals and achievement for every indicator")
    header(p)
    p.add("round", 24, 66, 170, 56, round_slicer())
    p.add("region", 206, 66, 190, 56, slicer(REGION, "Dropdown", "Region"))
    for k, i in enumerate(outcomes + outputs[1:]):
        x = 24 + k * 206
        p.panel(x, 130, 196, 94, "", "")
        p.add(f"card-{i['code']}", x + 6, 131, 184, 70, value_card(f"{i['code']} Actual", i["short"], TEAL if i["level"] == "Outcome" else BLUE, 22))
        p.add(f"note-{i['code']}", x + 6, 197, 184, 26, text_card(f"{i['code']} Card Note", 8, MUTED))
    p.panel(24, 234, 770, 264, "Indicator tracking table", "Outcomes cover supported facilities. Margin: 95% margin of error. Change: share of the planned change reached.")
    p.add("itt", 34, 272, 750, 222, table([
        (col("Indicators", "Indicator"), "Indicator"), (col("Indicators", "Unit"), "Unit"), (meas("Baseline Value"), "Baseline"), (meas("Target"), "Target"),
        (meas("Actual"), "Actual"), (meas("Margin of Error"), "Margin"), (meas("Achievement %"), "Achieved"), (meas("Planned Change Reached %"), "Change"),
        (meas("Target Status"), "Status")]))  # fmt: skip
    p.panel(24, 508, 770, 192, "Mean readiness index by region and study group", "Selected round")
    by_region = column_chart(REGION, [(meas("OC1 Group Value"), "Mean index")], series=GROUP, kind="clusteredBarChart", labels=True, value_axis=False, legend="Right")
    p.add("by-region", 34, 546, 750, 150, named_colors(by_region, GROUP, GROUP_COLORS))
    p.panel(806, 234, 450, 466, "Outcomes: baseline, target and actual", "Supported facilities. Index in points, the others in % of facilities.")
    p.add("outcomes", 816, 274, 430, 418, column_chart(col("Indicators", "Short Name"), [(meas("Baseline Value"), "Baseline"), (meas("Target"), "Target"), (meas("Actual"), "Actual")],
          kind="clusteredBarChart", colors=[SAND, "#A9B8BD", TEAL], labels=True, label_room=42), filters=only_outcomes("f-outcomes-1"))
    pages.append(p)

    # 2 -------------------------------------------------------------------------------------------
    p = Page("indicator", "Indicator detail", "One indicator by district, facility type, region and study group")
    header(p)
    ind = col("Indicators", "Indicator")
    p.add("indicator", 24, 66, 400, 56, slicer(ind, "Dropdown", "Indicator", single=(ind, outcomes[0]["name"])), filters=only_outcomes("f-outcomes-2"))
    p.add("round", 436, 66, 170, 56, round_slicer())
    p.add("region", 618, 66, 190, 56, slicer(REGION, "Dropdown", "Region"))
    for k, (m, label) in enumerate([("Baseline Value", "Baseline"), ("Target", "Target"), ("Actual", "Actual"), ("Achievement %", "Achieved")]):
        p.panel(24 + k * 152, 130, 142, 84)
        p.add(f"card-{k}", 28 + k * 152, 134, 134, 76, value_card(m, label, [SAND, MUTED, TEAL, INK][k], 20))
    p.panel(632, 130, 624, 84, "Definition", "")
    p.add("definition", 644, 154, 600, 54, text_card("Indicator Definition", 10, INK))
    p.panel(24, 226, 600, 474, "By district", "All sampled facilities in the district, supported or not")
    p.add("district", 34, 264, 580, 428, column_chart(col("Districts", "District"), [(meas("Indicator Value"), "Value")], kind="clusteredBarChart", colors=[TEAL],
          sort_by=meas("Indicator Value"), labels=True))
    p.panel(636, 226, 620, 230, "By facility type and study group", "Weighted values for the selected round")
    p.add("type", 646, 264, 600, 186, named_colors(column_chart(col("Facility Types", "Facility Type"), [(meas("Value by Type"), "Value")], series=GROUP, labels=True), GROUP, GROUP_COLORS))
    p.panel(636, 468, 620, 232, "By region", "Weighted values for the selected round")
    p.add("region-chart", 646, 506, 600, 188, named_colors(column_chart(REGION, [(meas("Value by Type"), "Value")], series=GROUP, labels=True), GROUP, GROUP_COLORS))
    pages.append(p)

    # 3 -------------------------------------------------------------------------------------------
    p = Page("map", "Readiness map", "Mean readiness index by district, with the five domains")
    header(p)
    p.add("round", 24, 66, 170, 56, round_slicer())
    p.add("region", 206, 66, 190, 56, slicer(REGION, "Dropdown", "Region"))
    p.panel(24, 130, 560, 570, "Mean readiness index by district", "Real district boundaries, synthetic scores. Darker is higher. Grey districts are not in the sample.")
    p.add("map", 44, 168, 520, 526, image_table("Readiness Map", 480))
    p.panel(596, 130, 660, 270, "Five readiness domains", "Weighted mean score, 0 to 100")
    p.add("domains", 606, 168, 640, 226, named_colors(column_chart(col("Domain Results", "Domain"), [(meas("Domain Score"), "Score")], series=GROUP, labels=True), GROUP, GROUP_COLORS))
    p.panel(596, 412, 660, 288, "Districts", "Facilities assessed and mean readiness index in the selected round")
    p.add("districts", 606, 450, 640, 244, table([(col("Districts", "District"), "District"), (REGION, "Region"), (GROUP, "Study group"), (meas("Facilities Assessed"), "Facilities"),
          (meas("OC1 Group Value"), "Readiness index")], sort_by=meas("OC1 Group Value")))
    pages.append(p)

    # 4 -------------------------------------------------------------------------------------------
    p = Page("quality", "Data quality", "High-frequency checks by enumerator and the data quality assessment")
    header(p)
    p.add("round", 24, 66, 170, 56, round_slicer("Baseline"))
    p.add("region", 206, 66, 190, 56, slicer(REGION, "Dropdown", "Region"))
    cards = [("Submissions", "Records", INK), ("Flag Rate %", "Records flagged", CORAL), ("Check Precision %", "Flags that were right", TEAL),
             ("Check Recall %", "Seeded problems found", TEAL), ("DQA Result", "DQA metrics", INK)]
    for k, (m, label, c) in enumerate(cards):
        p.panel(408 + k * 171, 66, 161, 72)
        p.add(f"card-{k}", 412 + k * 171, 68, 153, 68, value_card(m, label, c, 17))
    p.panel(24, 150, 610, 270, "Share of records flagged, by enumerator", "Fictional enumerator codes. Both rounds, so that a change after training shows.")
    enumerator = named_colors(column_chart(col("Enumerators", "Enumerator"), [(meas("Flag Rate %"), "Flagged")], series=ROUND), ROUND, ROUND_COLORS)
    p.add("enumerators", 34, 188, 590, 226, enumerator)
    p.panel(646, 150, 610, 270, "Flags by check", "One record can fail several checks")
    p.add("checks", 656, 188, 590, 226, column_chart(col("Checks", "Check"), [(meas("Flag Count"), "Flags")], kind="clusteredBarChart", colors=[CORAL], sort_by=meas("Flag Count"), labels=True, label_room=42))
    p.panel(24, 432, 770, 268, "Data quality assessment", "Five standards: validity, integrity, precision, reliability, timeliness")
    p.add("dqa", 34, 470, 750, 224, table([(col("DQA Results", "Standard"), "Standard"), (col("DQA Results", "Metric"), "Metric"), (meas("DQA Value"), "Result"),
          (meas("DQA Limit"), "Limit"), (col("DQA Results", "Direction"), "Rule"), (col("DQA Results", "Unit"), "Unit"), (meas("DQA Result"), "Status")]))
    p.panel(806, 432, 450, 268, "Records per field day", "Records sent, and records with a flag")
    p.add("daily", 816, 470, 430, 224, line_chart(col("Date", "Date"), [(meas("Submissions"), "Records"), (meas("Flagged Records"), "Flagged")], colors=["#A9B8BD", CORAL]))
    pages.append(p)

    # 5 -------------------------------------------------------------------------------------------
    p = Page("evaluation", "Evaluation and learning", "Difference in differences on synthetic data with a known, planted effect")
    header(p)
    p.panel(24, 72, 1232, 58)
    p.add("headline", 34, 80, 1212, 42, text_card("Evaluation Headline", 13, INK, bold=True))
    p.panel(24, 142, 380, 306, "Baseline and endline, by study group", "Mean readiness index, all sampled facilities")
    p.add("did", 34, 180, 360, 262, named_colors(column_chart(ROUND, [(meas("OC1 Group Value"), "Mean index")], series=GROUP, labels=True), GROUP, GROUP_COLORS))
    p.panel(416, 142, 470, 306, "Registered analyses", "Planned before the endline. The injected effect is known only because the data is synthetic.")
    ev = "Evaluation Effects"
    p.add("effects", 426, 180, 454, 262, table([(col(ev, "Analysis"), "Analysis"), (col(ev, "Outcome"), "Outcome"), (meas("Outcome Effect"), "Estimate"),
          (meas("Outcome Low"), "Low"), (meas("Outcome High"), "High"), (meas("Outcome Injected"), "Injected")]))
    p.panel(898, 142, 358, 306, "What explains the variation?", "Share of the variation in the index, by domain")
    p.add("research", 908, 180, 338, 262, column_chart(col("Research Shares", "Domain"), [(meas("Variation Share %"), "Share")], kind="clusteredBarChart", colors=[PLUM],
          sort_by=meas("Variation Share %"), labels=True))
    p.panel(24, 460, 380, 240, "Before the programme", "Gap between the groups in routine assessments, against 2025")
    p.add("trend", 34, 498, 360, 196, column_chart(col("Pre-programme Trend", "Assessment Year"), [(meas("Pre-programme Difference"), "Difference")], colors=[SAND], labels=True))
    p.panel(416, 460, 840, 240, "Action tracker", "What the programme decided to change, who does it and by when")
    act = "Action Tracker"
    p.add("actions", 426, 498, 820, 196, table([(col(act, "Action"), "No."), (col(act, "Decision"), "Decision"), (col(act, "Owner"), "Owner"),
          (col(act, "Due"), "Due"), (col(act, "Status"), "Status")], widths=[40, 474, 124, 86, 80]))
    pages.append(p)

    # 6 -------------------------------------------------------------------------------------------
    p = Page("about", "About this report", "Where the numbers come from and what they are not")
    header(p)
    p.panel(24, 72, 1232, 628)
    bold = {"fontWeight": "bold", "fontSize": "12pt"}
    p.add("notes", 44, 90, 1190, 590, textbox([
        ("Synthetic data, fictional programme", bold),
        ("Every facility, answer, enumerator and result in this report is made up by a data generator. Only the district boundaries are real. "
         "The report shows how a monitoring system works. It says nothing about health facilities in any country.", {}),
        ("", {}), ("Where the numbers come from", bold),
        ("A local ODK Central server takes the synthetic submissions. The pipeline extracts and checks them, builds the indicators in dbt and exports small CSV files. "
         "This model reads those files and calculates the values again in DAX.", {}),
        ("", {}), ("The evaluation", bold),
        ("The generator planted a known effect, and the evaluation recovers it. It is a test of the method, not evidence of impact.", {}),
        ("", {}), ("Access by region", bold),
        ("Four roles limit district, facility type and enumerator results to one region. The national tracking table, the data quality assessment and the evaluation stay visible to all roles.", {}),
        ("", {}), ("Not affiliated with ODK, KoboToolbox, WHO or Microsoft. District boundaries: Natural Earth, public domain.", {"color": MUTED, "fontSize": "9pt"}),
    ]))  # fmt: skip
    pages.append(p)
    return pages


def background(page: Page) -> str:
    font = "font-family='Inter, Segoe UI, Arial'"
    out = [
        "<svg xmlns='http://www.w3.org/2000/svg' width='1280' height='720' viewBox='0 0 1280 720'>",
        f"<defs><linearGradient id='h' x1='0' y1='0' x2='1' y2='0'><stop offset='0' stop-color='{DEEP}'/><stop offset='1' stop-color='{DEEP2}'/></linearGradient></defs>",
        f"<rect width='1280' height='720' fill='{PAGE}'/><rect width='1280' height='60' fill='url(#h)'/>",
        "<rect x='24' y='17' width='26' height='26' rx='6' fill='none' stroke='white' stroke-width='2'/><path d='M30 30 L35 36 L45 24' stroke='white' stroke-width='2.4' fill='none'/>",
        f"<text x='62' y='27' {font} font-size='18' font-weight='600' fill='white'>Facility readiness programme (fictional)</text>",
        f"<text x='62' y='46' {font} font-size='12' fill='#CFE3E6'>{escape(page.title)}: {escape(page.subtitle[0].lower() + page.subtitle[1:])}</text>",
    ]
    for x, y, w, h, title, note in page.panels:
        out.append(f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='10' fill='{PANEL}' stroke='{LINE}'/>")
        if title:
            out.append(f"<text x='{x + 14}' y='{y + 20}' {font} font-size='13' font-weight='600' fill='{INK}'>{escape(title)}</text>")
        if note:
            out.append(f"<text x='{x + 14}' y='{y + 34}' {font} font-size='10' fill='{MUTED}'>{escape(note)}</text>")
    return "\n".join([*out, "</svg>"])


def theme() -> dict:
    solid = lambda c: {"solid": {"color": c}}  # noqa: E731
    label = lambda size, face, c: {"fontSize": size, "fontFace": face, "color": c}  # noqa: E731
    off = [{"show": False}]
    return {
        "name": "Readiness", "dataColors": [TEAL, SAND, BLUE, CORAL, PLUM, "#A9B8BD", GREEN, DEEP2],
        "foreground": INK, "foregroundNeutralSecondary": MUTED, "background": PANEL, "backgroundLight": "#F7FAFA", "backgroundNeutral": LINE,
        "tableAccent": TEAL, "good": GREEN, "neutral": "#D7E0E2", "bad": CORAL, "maximum": "#0F4C5C", "center": "#7FB3BE", "minimum": "#EAF3F4",
        "textClasses": {"callout": label(22, "Segoe UI Semibold", INK), "title": label(12, "Segoe UI Semibold", INK),
                        "header": label(11, "Segoe UI Semibold", INK), "label": label(9, FONT, MUTED)},
        "visualStyles": {
            "*": {"*": {"background": off, "border": off, "dropShadow": off, "title": off, "visualHeader": off}},
            "page": {"*": {"outspace": [{"color": solid(PAGE)}], "background": [{"transparency": 0}]}},
            "slicer": {"*": {"items": [{"fontColor": solid(INK), "background": solid(PANEL)}]}},
        },
    }  # fmt: skip


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_background(page: Page) -> str:
    """The PNG is drawn again only when the SVG changed, so a rebuild on another machine leaves git clean."""
    svg, source, png = background(page), DESIGN / f"bg-{page.key}.svg", REG / f"bg-{page.key}.png"
    if not png.exists() or not source.exists() or source.read_text(encoding="utf-8") != svg:
        import cairosvg

        source.parent.mkdir(parents=True, exist_ok=True)
        png.parent.mkdir(parents=True, exist_ok=True)
        cairosvg.svg2png(bytestring=svg.encode(), write_to=str(png), output_width=2560, output_height=1440)
        source.write_text(svg, encoding="utf-8")
    return png.name


def main() -> None:
    indicators = yaml.safe_load((ROOT / "config" / "indicators.yaml").read_text())["indicators"]
    pages = build_pages(indicators)
    if (DEF / "pages").exists():
        shutil.rmtree(DEF / "pages")
    images = [write_background(p) for p in pages]
    write_json(REG / THEME, theme())
    write_json(ROOT / "powerbi" / "Merl.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": "Merl.Report"}}], "settings": {"enableAutoRecovery": True}})
    write_json(REPORT / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": "../Merl.SemanticModel"}}})
    write_json(REPORT / ".platform", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": NAME}, "config": {"version": "2.0", "logicalId": str(uuid.uuid5(SPACE, "report"))}})
    write_json(DEF / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    at = {"visual": "1.8.95", "report": "2.0.95", "page": "1.3.95"}
    write_json(DEF / "report.json", {
        "$schema": f"{SCHEMA}/report/3.0.0/schema.json",
        "themeCollection": {"baseTheme": {"name": "CY24SU10", "reportVersionAtImport": at, "type": "SharedResources"},
                            "customTheme": {"name": THEME, "reportVersionAtImport": at, "type": "RegisteredResources"}},
        "objects": {"outspacePane": [{"properties": {"expanded": lit("false"), "visible": lit("true")}}]},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources", "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": THEME, "path": THEME, "type": "CustomTheme"}, *[{"name": n, "path": n, "type": "Image"} for n in images]]}],
        "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True}})
    write_json(DEF / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json", "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})
    for p, img in zip(pages, images, strict=True):
        page = {
            "$schema": f"{SCHEMA}/page/2.0.0/schema.json", "name": p.name, "displayName": p.title, "displayOption": "FitToPage", "height": 720, "width": 1280,
            "objects": {"background": [{"properties": {"image": {"image": {
                "name": lit(s(img)), "url": {"expr": {"ResourcePackageItem": {"PackageName": "RegisteredResources", "PackageType": 1, "ItemName": img}}},
                "scaling": lit(s("Fit"))}}, "transparency": lit("0D")}}], "outspace": [{"properties": {"color": color(PAGE)}}]},
        }  # fmt: skip
        if p.key == "quality":  # the round choice must not hide the other round in the enumerator chart
            page["visualInteractions"] = [{"source": vid("quality-round"), "target": vid("quality-enumerators"), "type": "NoFilter"}]
        write_json(DEF / "pages" / p.name / "page.json", page)
        for v in p.visuals:
            write_json(DEF / "pages" / p.name / "visuals" / v["name"] / "visual.json", v)
    print(f"{len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuals")


if __name__ == "__main__":
    main()
