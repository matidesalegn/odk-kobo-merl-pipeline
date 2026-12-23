"""The pages: numbers from the last run, links that work, plain writing."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from merl import docs

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT / "README.md", ROOT / "DATA-RESPONSIBILITY.md", ROOT / "powerbi" / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]
NAMES = [str(p.relative_to(ROOT)) for p in PAGES]


def test_numbers_in_the_pages_match_the_exports():
    values = docs.blocks()
    for name in docs.PAGES:
        text = (ROOT / name).read_text(encoding="utf-8")
        assert docs.fill(text, values) == text, f"{name} is out of date. Run: uv run merl docs"


@pytest.mark.parametrize("name", NAMES)
def test_links_between_pages_work(name):
    page = ROOT / name
    for target in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8")):
        if target.startswith("http"):
            continue
        path, _, anchor = target.partition("#")
        file = (page.parent / path).resolve() if path else page
        assert file.exists(), f"{name}: {target}"
        if anchor:
            heads = re.findall(r"^#+ (.+)$", file.read_text(encoding="utf-8"), flags=re.M)
            assert anchor in {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads}, f"{name}: {target}"


@pytest.mark.parametrize("name", [*NAMES, "reports/quarterly-report.qmd"])
def test_plain_writing(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    assert "\u2013" not in text and "\u2014" not in text
    found = re.search(r"\b(cutting-edge|seamless|robust|leverage|powerful|world-class|state-of-the-art)\b", text, flags=re.I)
    assert not found, found


def test_linkedin_draft_is_short_enough():
    assert len(docs.blocks()["post"].split()) <= 150
