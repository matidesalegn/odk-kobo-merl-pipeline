"""Validate each XLSForm with pyxform and ODK Validate, and keep the XForm XML."""

from __future__ import annotations

import shutil

from pyxform.xls2xform import convert

from merl.config import ROOT
from merl.form.build import OUT, versions


def main() -> list[str]:
    if not shutil.which("java"):
        raise SystemExit("ODK Validate needs Java 11 or newer on the PATH.")
    notes = []
    for version in versions():
        path = OUT / version["file"]
        result = convert(xlsform=str(path), validate=True, pretty_print=True)
        path.with_suffix(".xml").write_text(result.xform + "\n", encoding="utf-8")
        warnings = [w for w in result.warnings if w.strip()]
        notes.append(f"{path.relative_to(ROOT)}: valid, {len(warnings)} warnings")
        notes += [f"  warning: {w}" for w in warnings]
    return notes
