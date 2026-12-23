"""Run dbt on the same DuckDB file, and record which submissions each build covers."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from merl import freshness, store
from merl.config import DB_PATH, ROOT
from merl.quality.hfc import rules


def dbt_build(select: str = "") -> int:
    folder = ROOT / "dbt"
    env = os.environ | {"MERL_DB": str(DB_PATH), "MERL_RETRAINING_RATE": str(rules()["retraining_flag_rate"]), "DO_NOT_TRACK": "1"}
    command = [str(Path(sys.executable).parent / "dbt"), "build", "--profiles-dir", str(folder), "--project-dir", str(folder)]
    if select:
        command += ["--select", select]
    code = subprocess.run(command, env=env, cwd=folder).returncode
    if not select:
        with store.connect() as con:
            freshness.record_build(con, code == 0)
    return code
