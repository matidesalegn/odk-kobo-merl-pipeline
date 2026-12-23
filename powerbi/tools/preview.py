"""Draw a preview of the report pages from the same layout and the same exported files.

    uv run python powerbi/tools/preview.py

This is not Power BI and the pictures are not screenshots of it. They show the layout and the numbers to
people who have no Power BI at hand. Every picture says so. Writes docs/images/powerbi-preview-*.png and
powerbi/preview.pdf.
"""

from __future__ import annotations

import io
import math
import textwrap
from pathlib import Path

import cairosvg
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import yaml  # noqa: E402
from build_model import country_path, map_column  # noqa: E402
from build_report import GROUP_COLORS, ROUND_COLORS, background, build_pages  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from measures import KEYS, data, evaluate, pick, the_indicator  # noqa: E402
from pbir import FONT, INK, LINE, MUTED, TEAL, Page  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "images"
NOTE = "Preview drawn by a script from the exported files. Not a Power BI screenshot."
plt.rcParams.update({"font.family": ["Inter", "DejaVu Sans"], "font.size": 9, "text.color": INK, "axes.edgecolor": LINE})
PERCENT = ("%",)
ORDER = {
    "round": ["Baseline", "Endline"], "group": ["Intervention", "Comparison"],
    "type": ["Health Centre II", "Health Centre III", "Health Centre IV"],
}  # fmt: skip


def field(p: dict) -> tuple[str, str, str]:
    kind = "Measure" if "Measure" in p["field"] else "Column"
    f = p["field"][kind]
    return kind, f["Expression"]["SourceRef"]["Entity"], f["Property"]


def values_of(key: str, ctx: dict) -> list:
    """Members of a column, in the order the report shows them."""
    if key in ORDER:
        return ORDER[key]
    if key in ("indicator", "short"):
        return list(pick("indicators", ctx)[key])
    table = {"district": "district", "region": "district", "domain": "domain", "check": "flags", "enumerator": "days", "date": "days", "year": "trend",
             "research_domain": "research"}[key]  # fmt: skip
    return sorted(pick(table, ctx)[key].unique())


def fmt(name: str, value, kind: str = "") -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if isinstance(value, str):
        return value
    if name in ("Actual", "Target", "Baseline Value", "Indicator Value") and kind == "count":
        return f"{value:,.0f}"
    if name.endswith("%"):
        return f"{value:.0%}"
    if name in ("Submissions", "Flagged Records", "Flag Count", "Facilities Assessed") or name[:3] in ("OP1", "OP2", "OP3"):
        return f"{value:,.0f}"
    return f"{value:,.1f}"


def solid(obj: dict) -> str:
    return obj["solid"]["color"]["expr"]["Literal"]["Value"].strip("'")


def series_colors(visual: dict, count: int) -> list[str]:
    points = visual["objects"].get("dataPoint", [])
    return [solid(p["properties"]["fill"]) for p in points] or [TEAL] * count


def draw_chart(ax, visual: dict, ctx: dict) -> None:
    state = visual["query"]["queryState"]
    key = KEYS[field(state["Category"]["projections"][0])[1:]]
    series = [(field(p)[2], p.get("displayName", field(p)[2])) for p in state["Y"]["projections"]]
    split = KEYS[field(state["Series"]["projections"][0])[1:]] if "Series" in state else None
    cats = values_of(key, ctx)
    if split:
        palette = GROUP_COLORS if split == "group" else ROUND_COLORS
        sets = [(v, [evaluate(series[0][0], {**ctx, key: c, split: v}) for c in cats], palette[v]) for v in values_of(split, {})]
    else:
        sets = [(label, [evaluate(m, {**ctx, key: c}) for c in cats], colour) for (m, label), colour in zip(series, series_colors(visual, len(series)), strict=False)]
    if "sortDefinition" in visual["query"]:
        order = sorted(range(len(cats)), key=lambda k: -(sets[0][1][k] or 0))
        cats, sets = [cats[k] for k in order], [(n, [v[k] for k in order], c) for n, v, c in sets]
    ax.set_facecolor("none")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=MUTED, length=0, labelsize=8)
    percent, labels = series[0][0].endswith("%"), "labels" in visual["objects"]
    n, kind = len(sets), visual["visualType"]
    if kind == "lineChart":
        for name, v, c in sets:
            ax.plot(cats, [x or 0 for x in v], color=c, lw=2, label=name)
        ax.grid(axis="y", color="#EEF2F3")
        ax.tick_params(axis="x", rotation=0)
        ax.xaxis.set_major_locator(matplotlib.dates.AutoDateLocator(maxticks=6))
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    else:
        width = 0.8 / n
        for k, (name, v, c) in enumerate(sets):
            pos = [i + (k - (n - 1) / 2) * width for i in range(len(cats))]
            v = [x or 0 for x in v]
            bars = ax.barh(pos, v, width * 0.92, color=c, label=name) if kind == "clusteredBarChart" else ax.bar(pos, v, width * 0.92, color=c, label=name)
            if labels:
                ax.bar_label(bars, [fmt("%" if percent else series[0][0], x) for x in v], fontsize=7.5, color=MUTED, padding=2)
        names = [textwrap.fill(str(c), 22 if kind == "clusteredBarChart" else 14) for c in cats]
        if kind == "clusteredBarChart":
            ax.set_yticks(range(len(cats)), names)
            ax.invert_yaxis()
            ax.set_xticks([])
            ax.margins(x=0.12)
        else:
            ax.set_xticks(range(len(cats)), names, fontsize=6.5 if len(cats) > 12 else 8)
            ax.margins(y=0.15)
            ax.grid(axis="y", color="#EEF2F3")
            ax.set_axisbelow(True)
    if percent and kind != "clusteredBarChart":
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))
    if n > 1:
        if "'Right'" in str(visual["objects"]["legend"]):
            ax.legend(loc="upper left", frameon=False, fontsize=8, bbox_to_anchor=(1.0, 1.0), borderaxespad=0.1)
        else:
            ax.legend(loc="lower right", ncols=n, frameon=False, fontsize=8, bbox_to_anchor=(1, 1.0), borderaxespad=0.1)


def table_rows(columns: list, ctx: dict) -> list[list[str]]:
    keys = [KEYS[f[1:]] for f, _ in columns if f[0] == "Column"]
    table = {"indicator": "indicators", "district": "district", "standard": "dqa", "analysis": "effects", "action": "actions"}[keys[0]]
    if "region" in ctx and table not in ("district",):
        ctx = {k: v for k, v in ctx.items() if k != "region" or table == "indicators"}
    out = []
    for member in pick(table, ctx)[keys].drop_duplicates().itertuples(index=False):
        inner = {**ctx, **dict(zip(keys, member, strict=True))}
        kind = the_indicator(inner)["kind"] if table == "indicators" else ""
        out.append([str(inner[KEYS[f[1:]]]) if f[0] == "Column" else fmt(f[2], evaluate(f[2], inner), kind) for f, _ in columns])
    return out


def draw_table(fig, box, visual: dict, ctx: dict) -> None:
    x, y, w, h = box
    columns = [(field(p), p.get("displayName", "")) for p in visual["query"]["queryState"]["Values"]["projections"]]
    rows = table_rows(columns, ctx)
    if "sortDefinition" in visual["query"]:
        rows.sort(key=lambda r: -float(r[-1]))
    fixed = [float(w["properties"]["value"]["expr"]["Literal"]["Value"][:-1]) for w in visual["objects"].get("columnWidth", [])]
    longest = fixed or [max([len(c[1])] + [min(len(r[k]), 52) for r in rows]) + 3 for k, c in enumerate(columns)]
    starts = [x + 6 + (w - 12) * sum(longest[:k]) / sum(longest) for k in range(len(columns))]
    wide = [max(8, round(n * (w / sum(longest)) / 5.6)) for n in longest]
    text = lambda tx, ty, t, **k: fig.text(tx / 1280, 1 - ty / 720, t, va="top", **k)  # noqa: E731
    for (_, title), sx in zip(columns, starts, strict=True):
        text(sx, y + 4, title, fontsize=8, color=MUTED, weight="semibold")
    top = y + 24
    for r in rows:
        cells = [textwrap.wrap(c, n) or [""] for c, n in zip(r, wide, strict=True)]
        height = 8 + 12 * max(len(c) for c in cells)
        if top + height > y + h - (14 if r is not rows[-1] else 0):
            text(x + 6, y + h - 12, f"and {len(rows) - rows.index(r)} more rows (scroll in Power BI)", fontsize=7.5, color=MUTED)
            break
        for c, sx, cell in zip(cells, starts, r, strict=True):
            colour = {"Met": "#2E7D5B", "Close": "#A86A12", "Not met": "#C8553D"}.get(cell, INK)
            text(sx, top + 3, "\n".join(c), fontsize=8.2, color=colour, linespacing=1.15)
        top += height
        fig.add_artist(plt.Line2D([(x + 4) / 1280, (x + w - 4) / 1280], [1 - top / 720] * 2, color="#EEF2F3", lw=0.8))


def map_svg(ctx: dict) -> str:
    """The same shapes and colours that the DAX measure writes."""
    shapes = {}
    for line in "\n".join(map_column()).splitlines():
        if '", "M' in line:
            code, path = line.strip().rstrip(",").split('", "', 1)
            outline, _, position = path.partition('" & "|')
            shapes[code.strip('" ')] = (outline, position.rstrip('"').split("|"))
    parts = []
    for code, (outline, (lx, ly)) in shapes.items():
        score = evaluate("OC1 Group Value", {**ctx, "district_code": code})
        shade = min(1, max(0, (score - 50) / 25))
        fill = f"rgb({222 - 202 * shade:.0f},{238 - 168 * shade:.0f},{236 - 146 * shade:.0f})"
        ink = "white" if shade > 0.5 else "rgb(20,50,64)"
        parts.append(f"<path d='{outline}' fill='{fill}' stroke='white'/><text x='{lx}' y='{ly}' text-anchor='middle' font-family='Inter' font-size='11' font-weight='600' fill='{ink}'>{score:.0f}</text>")
    return f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 400' width='400' height='400'><path d='{country_path()}' fill='rgb(240,243,245)' stroke='rgb(190,200,206)'/>{''.join(parts)}</svg>"


def image(fig, box, svg: str, scale: float = 2) -> None:
    x, y, w, h = box
    ax = fig.add_axes([x / 1280, 1 - (y + h) / 720, w / 1280, h / 720])
    ax.imshow(plt.imread(io.BytesIO(cairosvg.svg2png(bytestring=svg.encode(), scale=scale))))
    ax.axis("off")


def draw_page(page: Page):
    fig = plt.figure(figsize=(12.8, 7.2), dpi=150)
    image(fig, (0, 0, 1280, 720), background(page))
    ctx = {}
    for v in page.visuals:  # slicers that start on a value set the filter for the page
        visual = v["visual"]
        chosen = visual.get("objects", {}).get("general", [{}])[0].get("properties", {}).get("filter") if visual["visualType"] == "slicer" else None
        if chosen:
            ctx[KEYS[field(visual["query"]["queryState"]["Values"]["projections"][0])[1:]]] = chosen["filter"]["Where"][0]["Condition"]["In"]["Values"][0][0]["Literal"]["Value"].strip("'")
    for v in page.visuals:
        visual, p = v["visual"], v["position"]
        box = (p["x"], p["y"], p["width"], p["height"])
        x, y, w, h = box
        text = lambda tx, ty, t, **k: fig.text(tx / 1280, 1 - ty / 720, t, **k)  # noqa: E731,B023
        inner = {k: v2 for k, v2 in ctx.items() if not (page.key == "quality" and k == "round" and "Flag Rate %" in str(visual) and "Series" in str(visual))}
        if any(f["field"].get("Column", {}).get("Property") == "Level" for f in v.get("filterConfig", {}).get("filters", [])):
            inner["level"] = "Outcome"
        kind = visual["visualType"]
        if kind == "slicer":
            key = KEYS[field(visual["query"]["queryState"]["Values"]["projections"][0])[1:]]
            text(x + 8, y + 16, key.capitalize(), fontsize=8, color=MUTED)
            fig.add_artist(plt.Rectangle(((x + 6) / 1280, 1 - (y + 50) / 720), (w - 12) / 1280, 28 / 720, fc="white", ec=LINE))
            text(x + 14, y + 41, ctx.get(key, "All"), fontsize=9)
            text(x + w - 24, y + 41, "v", fontsize=8, color=MUTED)
        elif kind == "card":
            q = visual["query"]["queryState"]["Values"]["projections"][0]
            label = visual["objects"]["labels"][0]["properties"]
            size, colour = float(label["fontSize"]["expr"]["Literal"]["Value"][:-1]), solid(label["color"])
            value = fmt(field(q)[2], evaluate(field(q)[2], inner))
            if "displayName" in q:
                text(x + w / 2, y + h * 0.55, value, fontsize=size * 0.75, color=colour, ha="center", weight="semibold")
                text(x + w / 2, y + h * 0.85, q["displayName"], fontsize=8, color=MUTED, ha="center")
            elif page.key and "Data As Of" in str(q):
                text(x + w - 6, y + 16, value, fontsize=8, color=colour, ha="right")
            else:
                text(x + 8, y + h / 2, textwrap.fill(value, round(w / (size * 0.52))), fontsize=size * 0.78, color=colour, va="center")
        elif kind == "tableEx" and "Readiness Map" in str(visual):
            image(fig, (x, y, min(w, h), min(w, h)), map_svg(inner), 3)
        elif kind == "tableEx":
            draw_table(fig, box, visual, inner)
        elif kind == "textbox":
            ty = y + 14
            for para in visual["objects"]["general"][0]["properties"]["paragraphs"]:
                run = para["textRuns"][0]
                big = run["textStyle"].get("fontWeight") == "bold"
                for line in textwrap.wrap(run["value"], 170) or [""]:
                    text(x, ty, line, fontsize=11 if big else 9.5, weight="semibold" if big else "normal")
                    ty += 20
        else:
            left = 118 if kind == "clusteredBarChart" else 34
            w -= 90 if "'Right'" in str(visual["objects"]["legend"]) else 0  # room for a legend beside the chart
            draw_chart(fig.add_axes([(x + left) / 1280, 1 - (y + h - 26) / 720, (w - left - 12) / 1280, (h - 48) / 720]), visual, inner)
    text(1262, 714, NOTE, fontsize=7.5, color="#9A5B14", ha="right")
    return fig


def main() -> None:
    assert FONT
    indicators = yaml.safe_load((ROOT / "config" / "indicators.yaml").read_text())["indicators"]
    OUT.mkdir(parents=True, exist_ok=True)
    assert data()
    with PdfPages(ROOT / "powerbi" / "preview.pdf", metadata={"Title": "Report layout preview (not Power BI)", "CreationDate": None}) as pdf:
        for page in build_pages(indicators):
            fig = draw_page(page)
            fig.savefig(OUT / f"powerbi-preview-{page.key}.png", dpi=150, metadata={"Software": None})
            pdf.savefig(fig, dpi=150)
            plt.close(fig)
            print(f"docs/images/powerbi-preview-{page.key}.png")


if __name__ == "__main__":
    main()
