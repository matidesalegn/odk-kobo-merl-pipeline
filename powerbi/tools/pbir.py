"""Small helpers that write Power BI report files (PBIR): fields, visuals and containers."""

from __future__ import annotations

import hashlib

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VC = f"{SCHEMA}/visualContainer/2.4.0/schema.json"
M = "_Measures"

# palette
DEEP, DEEP2 = "#123C46", "#1D5C63"
TEAL, SAND, CORAL, BLUE, PLUM = "#14708A", "#E0A458", "#C8553D", "#3D7EA6", "#7A5C8E"
GREEN = "#2E7D5B"
INK, MUTED, PAGE, PANEL, LINE = "#14323A", "#5C7079", "#F2F5F5", "#FFFFFF", "#DEE6E8"
FONT = "Segoe UI"
SEMIBOLD = "'Segoe UI Semibold', wf_segoe-ui_semibold, helvetica, arial, sans-serif"


# ---------------------------------------------------------------- JSON helpers
def lit(value) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def s(text: str) -> str:  # a string literal for PBIR
    return "'" + text.replace("'", "''") + "'"


def color(hex_: str) -> dict:
    return {"solid": {"color": lit(s(hex_))}}


def col(entity: str, prop: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def meas(prop: str, entity: str = M) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field: dict, display: str | None = None, active: bool | None = None) -> dict:
    kind = "Column" if "Column" in field else "Measure"
    entity = field[kind]["Expression"]["SourceRef"]["Entity"]
    prop = field[kind]["Property"]
    p = {"field": field, "queryRef": f"{entity}.{prop}", "nativeQueryRef": display or prop}
    if display:
        p["displayName"] = display
    if active is not None:
        p["active"] = active
    return p


def qref(field: dict) -> str:
    kind = "Column" if "Column" in field else "Measure"
    return f"{field[kind]['Expression']['SourceRef']['Entity']}.{field[kind]['Property']}"


def vid(name: str) -> str:
    return hashlib.sha1(name.encode()).hexdigest()[:20]


def container_off() -> dict:
    """No title, background, border or shadow: the page background draws the panel."""
    return {
        "title": [{"properties": {"show": lit("false")}}],
        "background": [{"properties": {"show": lit("false")}}],
        "border": [{"properties": {"show": lit("false")}}],
        "dropShadow": [{"properties": {"show": lit("false")}}],
        "visualHeader": [{"properties": {"show": lit("false")}}],
    }


def categorical_filter(field: dict, values: list[str], name: str) -> dict:
    kind = "Column"
    entity = field[kind]["Expression"]["SourceRef"]["Entity"]
    alias = entity[0].lower()
    return {
        "name": vid(name),
        "field": field,
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": alias, "Entity": entity, "Type": 0}],
            "Where": [{
                "Condition": {
                    "In": {
                        "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": alias}}, "Property": field[kind]["Property"]}}],
                        "Values": [[{"Literal": {"Value": s(v)}}] for v in values],
                    }
                }
            }],
        },
        "howCreated": "User",
        "isHiddenInViewMode": True,
    }


class Page:
    def __init__(self, key: str, title: str, subtitle: str):
        self.key, self.title, self.subtitle = key, title, subtitle
        self.name = vid("page-" + key)
        self.visuals: list[dict] = []
        self.panels: list[tuple] = []  # x, y, w, h, title, note
        self.z = 1000

    def panel(self, x, y, w, h, title="", note=""):
        self.panels.append((x, y, w, h, title, note))

    def add(self, name: str, x, y, w, h, visual: dict, filters: list | None = None):
        widths = [float(c["properties"]["value"]["expr"]["Literal"]["Value"][:-1]) for c in visual.get("objects", {}).get("columnWidth", [])]
        if sum(widths) > w:  # Power BI would hide the last columns behind a scroll bar
            raise ValueError(f"{self.key}-{name}: columns need {sum(widths):.0f} pixels and the table has {w}")
        self.z += 100
        v = {
            "$schema": VC,
            "name": vid(self.key + "-" + name),
            "position": {"x": x, "y": y, "z": self.z, "height": h, "width": w, "tabOrder": self.z},
            "visual": visual,
        }
        if filters:
            v["filterConfig"] = {"filters": filters}
        self.visuals.append(v)


# ---------------------------------------------------------------- visual builders
def axis_style(objects: dict) -> dict:
    font = {"fontFamily": lit(s(FONT)), "fontSize": lit("9D"), "labelColor": color(MUTED)}
    objects.setdefault("categoryAxis", [{"properties": {**font, "showAxisTitle": lit("false"), "gridlineShow": lit("false")}}])
    objects.setdefault("valueAxis", [{"properties": {**font, "showAxisTitle": lit("false"), "gridlineColor": color("#EEF2F7"), "gridlineStyle": lit(s("dotted"))}}])
    return objects


def line_chart(category, ys, series=None, colors=None, legend=True) -> dict:
    qs = {"Category": {"projections": [proj(category, active=True)]}, "Y": {"projections": [proj(y, d) for y, d in ys]}}
    if series:
        qs["Series"] = {"projections": [proj(series)]}
    obj = axis_style({})
    obj["legend"] = [{"properties": {"show": lit("true" if legend else "false"), "position": lit(s("TopRight")), "fontSize": lit("9D"), "labelColor": color(MUTED)}}]
    obj["lineStyles"] = [{"properties": {"strokeWidth": lit("2L")}}]
    if colors:
        obj["dataPoint"] = [{"properties": {"fill": color(c)}, "selector": {"metadata": qref(y)}} for (y, _), c in zip(ys, colors)]
    return {"visualType": "lineChart", "query": {"queryState": qs}, "objects": obj,
            "visualContainerObjects": container_off(), "drillFilterOtherVisuals": True}


def column_chart(category, ys, series=None, colors=None, kind="clusteredColumnChart", sort_by=None, desc=True, labels=False,
                 parameter=None, parent=None, label_room=None, value_axis=True, legend="TopRight") -> dict:
    """parameter: a field parameter that swaps the category. parent: an outer axis level, such as the year over months.

    label_room: the share of the width, in percent, that long category names may use. Power BI cuts them at 25.
    """
    qs = {"Category": {"projections": [proj(category, active=True)]}, "Y": {"projections": [proj(y, d) for y, d in ys]}}
    if series:
        qs["Series"] = {"projections": [proj(series)]}
    if parameter:
        qs["Category"]["fieldParameters"] = [{"parameterExpr": parameter, "index": 0, "length": 1}]
    if parent:
        qs["Category"]["projections"].insert(0, proj(parent, active=True))
    query = {"queryState": qs}
    if sort_by:
        query["sortDefinition"] = {"sort": [{"field": sort_by, "direction": "Descending" if desc else "Ascending"}], "isDefaultSort": True}
    elif parent:
        query["sortDefinition"] = {"sort": [{"field": f, "direction": "Ascending"} for f in (parent, category)], "isDefaultSort": False}
    obj = axis_style({})
    if parent:
        obj["categoryAxis"][0]["properties"]["concatenateLabels"] = lit("false")
    if label_room:
        obj["categoryAxis"][0]["properties"]["maxMarginFactor"] = lit(f"{label_room}L")
    if not value_axis:
        obj["valueAxis"][0]["properties"]["show"] = lit("false")
    obj["legend"] = [{"properties": {"show": lit("true" if (series or len(ys) > 1) else "false"), "position": lit(s(legend)), "fontSize": lit("9D"), "labelColor": color(MUTED)}}]
    if colors and not series and len(ys) == 1:  # with one measure Power BI ignores a colour that is tied to the measure
        obj["dataPoint"] = [{"properties": {"defaultColor": color(colors[0]), "fill": color(colors[0])}}]
    elif colors and not series:
        obj["dataPoint"] = [{"properties": {"fill": color(c)}, "selector": {"metadata": qref(y)}} for (y, _), c in zip(ys, colors)]
    elif colors:
        obj["dataPoint"] = [{"properties": {"fill": color(colors[0])}}]
    if labels:
        obj["labels"] = [{"properties": {"show": lit("true"), "fontSize": lit("9D"), "color": color(MUTED)}}]
    return {"visualType": kind, "query": query, "objects": obj,
            "visualContainerObjects": container_off(), "drillFilterOtherVisuals": True}




def text_card(measure: str, size: int = 11, fg: str = INK, align: str = "left", bold=False) -> dict:
    return {
        "visualType": "card",
        "query": {"queryState": {"Values": {"projections": [proj(meas(measure))]}}},
        "objects": {
            "labels": [{"properties": {"fontSize": lit(f"{size}D"), "color": color(fg), "fontFamily": lit(s(SEMIBOLD if bold else FONT))}}],
            "categoryLabels": [{"properties": {"show": lit("false")}}],
            "wordWrap": [{"properties": {"show": lit("true")}}],
        },
        "visualContainerObjects": container_off(),
        "drillFilterOtherVisuals": True,
    }


def value_card(measure: str, label: str, fg: str = INK, size: int = 22) -> dict:
    v = text_card(measure, size, fg, bold=True)
    v["objects"]["categoryLabels"] = [{"properties": {"show": lit("true"), "fontSize": lit("9D"), "color": color(MUTED)}}]
    v["query"]["queryState"]["Values"]["projections"][0]["displayName"] = label
    return v


def slicer(field: dict, mode: str = "Dropdown", title: str = "", single: tuple[dict, str] | None = None) -> dict:
    """single = (column, value): one choice at a time, starting on that value."""
    v = {
        "visualType": "slicer",
        "query": {"queryState": {"Values": {"projections": [proj(field, active=True)]}}},
        "objects": {
            "data": [{"properties": {"mode": lit(s(mode))}}],
            "header": [{"properties": {"show": lit("true"), "fontColor": color(MUTED), "textSize": lit("9D"), "text": lit(s(title))}}] if title else [],
            "items": [{"properties": {"fontColor": color(INK), "textSize": lit("10D"), "background": color(PANEL)}}],
        },
        "visualContainerObjects": container_off(),
        "drillFilterOtherVisuals": True,
    }
    if single:
        field_, value = single
        v["objects"]["selection"] = [{"properties": {"strictSingleSelect": lit("true"), "selectAllCheckboxEnabled": lit("false")}}]
        v["objects"]["general"] = [{"properties": {"filter": {"filter": categorical_filter(field_, [value], "initial")["filter"]}}}]
    return v


def table(columns: list[tuple[dict, str]], sort_by: dict | None = None, desc: bool = True, image_height: int = 20, widths: list[int] | None = None) -> dict:
    """widths: fixed column widths in pixels. Without them Power BI fits each column to its text."""
    query = {"queryState": {"Values": {"projections": [proj(f, d) for f, d in columns]}}}
    if sort_by:
        query["sortDefinition"] = {"sort": [{"field": sort_by, "direction": "Descending" if desc else "Ascending"}], "isDefaultSort": False}
    visual = {
        "visualType": "tableEx",
        "query": query,
        "objects": {
            "grid": [{"properties": {"imageHeight": lit(f"{image_height}D"), "imageWidth": lit("140D"), "gridVertical": lit("false"),
                                     "gridHorizontalColor": color("#EEF2F7"), "rowPadding": lit("3D"), "outlineColor": color(LINE)}}],
            "columnHeaders": [{"properties": {"fontColor": color(MUTED), "backColor": color(PANEL), "fontSize": lit("9D"), "fontFamily": lit(s(SEMIBOLD))}}],
            "values": [{"properties": {"fontColor": color(INK), "fontSize": lit("10D"), "backColorPrimary": color(PANEL), "backColorSecondary": color("#FAFBFD")}}],
            "total": [{"properties": {"totals": lit("false")}}],
        },
        "visualContainerObjects": container_off(),
        "drillFilterOtherVisuals": True,
    }
    if widths:
        visual["objects"]["columnHeaders"][0]["properties"]["autoSizeColumnWidth"] = lit("false")
        visual["objects"]["columnWidth"] = [{"properties": {"value": lit(f"{w}D")}, "selector": {"metadata": qref(f)}} for (f, _), w in zip(columns, widths, strict=True)]
    return visual






def named_colors(visual: dict, series: dict, colors: dict[str, str]) -> dict:
    """Give each series value its own colour, the same on every page."""
    visual["objects"]["dataPoint"] = [
        {"properties": {"fill": color(c)},
         "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": series, "Right": {"Literal": {"Value": s(value)}}}}}]}}
        for value, c in colors.items()
    ]
    return visual


def textbox(runs: list[tuple[str, dict]]) -> dict:
    paragraphs = []
    for text, style in runs:
        paragraphs.append({"textRuns": [{"value": text, "textStyle": {"fontFamily": FONT, "fontSize": "10pt", "color": INK, **style}}]})
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
            "visualContainerObjects": container_off(), "drillFilterOtherVisuals": True}
