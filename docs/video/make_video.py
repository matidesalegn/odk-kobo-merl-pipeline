"""Build the captioned slideshow and its GIF from the output of the last run.

Every slide says where its picture comes from. A screenshot in docs/images/screens/ replaces the saved
output on its slide. Needs ffmpeg.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import textwrap
from pathlib import Path

import matplotlib
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
SCREENS = ROOT / "docs" / "images" / "screens"
W, H, BAND, FPS, FADE = 1920, 1080, 190, 30, 0.5
DEEP, PANEL, WHITE, MUTED, TEAL, SAND = (18, 60, 70), (242, 245, 245), (255, 255, 255), (170, 196, 201), (20, 112, 138), (224, 164, 88)
INK = (20, 50, 58)
FONTS = Path(matplotlib.get_data_path()) / "fonts" / "ttf"


def font(size: int, bold: bool = False, mono: bool = False):
    name = "DejaVuSans" + ("Mono" if mono else "") + ("-Bold" if bold else "") + ".ttf"
    return ImageFont.truetype(str(FONTS / name), size)


def frame(caption: str, source: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGB", (W, H), PANEL)
    d = ImageDraw.Draw(im)
    d.rectangle((0, H - BAND, W, H), fill=DEEP)
    lines = textwrap.wrap(caption, 74)
    assert len(lines) <= 2, caption
    for k, line in enumerate(lines):
        d.text((70, H - BAND + 26 + k * 50), line, font=font(38, bold=True), fill=WHITE)
    d.text((70, H - 48), source, font=font(22), fill=MUTED)
    return im, d


def picture(path: Path, caption: str, source: str, crop: tuple | None = None) -> Image.Image:
    im, _ = frame(caption, source)
    pic = Image.open(path).convert("RGB")
    if crop:
        pic = pic.crop(tuple(int(c * s) for c, s in zip(crop, (pic.width, pic.height) * 2, strict=True)))
    scale = min((W - 100) / pic.width, (H - BAND - 60) / pic.height)
    pic = pic.resize((round(pic.width * scale), round(pic.height * scale)), Image.LANCZOS)
    im.paste(pic, ((W - pic.width) // 2, (H - BAND - pic.height) // 2))
    return im


def text(lines: list[tuple[str, tuple]], caption: str, source: str, size: int = 30) -> Image.Image:
    im, d = frame(caption, source)
    laid = [(part, c) for line, c in lines for part in (textwrap.wrap(line, int((W - 260) / (size * 0.602)), subsequent_indent="    ") or [""])]
    step = int(size * 1.55)
    top = (H - BAND - step * len(laid)) // 2
    assert top > 30, caption
    d.rounded_rectangle((90, top - 36, W - 90, top + step * len(laid) + 26), 16, fill=(14, 42, 50))
    for k, (part, c) in enumerate(laid):
        d.text((130, top + k * step), part, font=font(size, mono=True), fill=c)
    return im


def table(head: list[str], rows: list[list[str]], widths: list[float], caption: str, source: str, size: int = 32) -> Image.Image:
    im, d = frame(caption, source)
    total, left, wide = sum(widths), 90, W - 180
    xs = [left + wide * sum(widths[:k]) / total for k in range(len(widths) + 1)]
    rh = min(78, (H - BAND - 90) // (len(rows) + 1))
    top = (H - BAND - rh * (len(rows) + 1)) // 2
    for r, row in enumerate([head, *rows]):
        y = top + r * rh
        d.rectangle((left, y, left + wide, y + rh), fill=TEAL if r == 0 else WHITE if r % 2 else (234, 240, 241))
        for c, cell in enumerate(row):
            f = font(size, bold=r == 0)
            assert d.textlength(cell, font=f) <= xs[c + 1] - xs[c] - 24, cell
            colour = WHITE if r == 0 else {"Met": (46, 125, 91), "Close": (168, 106, 18)}.get(cell, INK)
            if c == 0:
                d.text((xs[c] + 20, y + rh / 2), cell, font=f, fill=colour, anchor="lm")
            else:
                d.text((xs[c + 1] - 20, y + rh / 2), cell, font=f, fill=colour, anchor="rm")
    return im


def title(big: str, small: list[str]) -> Image.Image:
    im = Image.new("RGB", (W, H), DEEP)
    d = ImageDraw.Draw(im)
    y = 330
    for line in textwrap.wrap(big, 40):
        d.text((140, y), line, font=font(66, bold=True), fill=WHITE)
        y += 92
    y += 30
    for line in small:
        for part in textwrap.wrap(line, 86):
            d.text((140, y), part, font=font(34), fill=MUTED)
            y += 54
    d.rectangle((140, 280, 300, 290), fill=SAND)
    return im


def slides() -> list[tuple[Image.Image, float]]:
    r = json.loads((ROOT / "exports" / "results.json").read_text())
    evidence = json.loads((ROOT / "docs" / "video" / "evidence.json").read_text())
    read = lambda name: pd.read_csv(ROOT / "exports" / f"{name}.csv")  # noqa: E731
    run, e, b = r["run_date"], r["evaluation"], r["hfc"]["baseline"]
    code, soft, warn = (214, 232, 235), (128, 200, 212), (240, 190, 120)
    out = [(title("Can a survey pipeline find the right answer?", ["Monitoring, evaluation, research and learning on ODK, dbt and Power BI.", "Synthetic data, fictional programme. A captioned slideshow made from saved output, not a screen recording."]), 4.5)]

    form = SCREENS / "form.png"
    if form.exists():
        out.append((picture(form, "The survey form is built from text files and runs on a local ODK Central.", "Screenshot: form preview on the local ODK Central"), 5))
    else:
        survey = pd.read_csv(ROOT / "forms" / "src" / "survey.csv", dtype=str).fillna("")
        keep = survey[survey["name"].isin(["survey_round", "district", "facility", "gps", "consent", "staff", "equipment_available", "medicines", "readiness_index_device"])]
        rows = [[x.type[:42], x.name] for x in keep.drop_duplicates("name").itertuples()]
        out.append((table(["Question type", "Name"], rows, [6, 4], "The survey form is built from text files and runs on a local ODK Central.", "From forms/src/survey.csv. Both form versions pass pyxform and ODK Validate."), 5))

    shot = SCREENS / "submission.png"
    caption = "Daily checks flag a bad record and write the reason back to the server."
    if shot.exists():
        out.append((picture(shot, caption, "Screenshot: a synthetic submission on the local ODK Central"), 5.5))
    else:
        lines = [("GET /submissions/{id}", soft), *[(f"  {k}: {v}", code) for k, v in evidence["record"].items()], (f"  reviewState: {evidence['reviewState']}", warn), ("", code),
                 ("GET /submissions/{id}/comments", soft), (f"  {evidence['comments'][0]}", warn)]
        out.append((text(lines, caption, f"Saved API answer from the local ODK Central, synthetic record, run of {run}"), 5.5))

    scores = read("hfc_scores").query("survey_round == 'baseline'").merge(read("checks"), on="check_name")
    rows = [[x.check_label, str(x.seeded), str(x.flagged), f"{x.precision:.0%}", f"{x.recall:.0%}"] for x in scores.itertuples()]
    out.append((table(["Check, baseline", "Planted", "Flagged", "Right", "Found"], rows, [5, 1.4, 1.4, 1.3, 1.3], f"The mistakes were planted, so the checks can be scored. They found {b['recall']:.0%} of the bad records.", f"From exports/hfc_scores.csv, run of {run}"), 5.5))

    itt = read("itt").query("survey_round == 'endline'").merge(read("indicators"), on="indicator_code").sort_values("sort_order")
    n = lambda v, k: "" if pd.isna(v) else f"{v:,.0f}" if k == "count" else f"{v:.1f}"  # noqa: E731
    rows = [[x.indicator_name, n(x.baseline, x.kind), n(x.target, x.kind), n(x.actual, x.kind), x.status] for x in itt.itertuples()]
    met = sum(x["status"] == "Met" for x in r["itt"].values())
    out.append((table(["Indicator", "Baseline", "Target", "Actual", "Status"], rows, [6, 1.4, 1.3, 1.3, 1.3], f"Seven tested indicators against their targets. {met} met, {len(rows) - met} close.", f"From exports/itt.csv, run of {run}"), 5.5))

    out.append((picture(ROOT / "reports" / "figures" / "evaluation.png", f"The evaluation finds {e['estimate']:.1f} points ({e['ci_low']:.1f} to {e['ci_high']:.1f}). The generator had planted {e['injected']:.1f}.", f"Chart from the quarterly report, run of {run}. The plan was committed before the endline data existed."), 6))

    shot = SCREENS / "powerbi-overview.png"
    if shot.exists():
        out.append((picture(shot, "Power BI as code: the model and the report are text files.", "Screenshot: the published Power BI report"), 5))
    else:
        out.append((picture(ROOT / "docs" / "images" / "powerbi-preview-overview.png", "Power BI as code: the model and the report are text files.", "Layout preview drawn by a script from the same files. Not a Power BI screenshot."), 5))
    out.append((title("All data here is synthetic. The code is open source.", ["github.com/matidesalegn/odk-kobo-merl-pipeline", "Not affiliated with ODK, KoboToolbox, WHO or Microsoft."]), 4))
    return out


def main() -> None:
    made = slides()
    with tempfile.TemporaryDirectory() as folder:
        inputs, chain = [], []
        for k, (im, seconds) in enumerate(made):
            path = Path(folder) / f"{k:02}.png"
            im.save(path)
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(seconds + FADE), "-i", str(path)]
            chain.append(f"[{k}]format=yuv420p,settb=AVTB[v{k}]")
        last, at = "v0", 0.0
        for k in range(1, len(made)):
            at += made[k - 1][1]
            chain.append(f"[{last}][v{k}]xfade=transition=fade:duration={FADE}:offset={at:.2f}[x{k}]")
            last = f"x{k}"
        video = ROOT / "docs" / "video" / "walkthrough.mp4"
        run = lambda *a: subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True)  # noqa: E731
        run(*inputs, "-filter_complex", ";".join(chain), "-map", f"[{last}]", "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video))
        gif = ROOT / "docs" / "images" / "walkthrough.gif"
        run("-i", str(video), "-vf", "fps=2,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=none", str(gif))
        made[0][0].save(ROOT / "docs" / "video" / "thumbnail.png")
    print(f"{len(made)} slides, {sum(s for _, s in made) + FADE:.1f} seconds, {video.stat().st_size // 1024} KB, GIF {gif.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
