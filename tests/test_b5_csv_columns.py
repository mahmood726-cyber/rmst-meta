"""B5: CSV rows with more cells than the header must not be imported with shifted columns.

Defect on master 439db8a: the import split each line on commas and read cells by position without checking the column
count, and chose the input mode from the first data row's cell count. A decimal comma ("1,2" for 1.2) adds a cell, so
  * "study,diff,se / A,1,2,0.4" imported A as diff = 1, SE = 2 and tau* = 0.4 and pooled it;
  * "study,diff,se,tau / A,1,2,0,4,12" (6 cells) switched the whole file to two-arm mode and misread every row.
Fix: the expected cell count comes from the header (or the most common row length when there is no header); a row with
non-empty cells beyond it is not imported and is named in a warning under the Import button.
Reference: R 4.6.0 / metafor 5.2.1, rma(yi, sei, method = "REML") on rows B and C: estimate 1.4076923076923076.
Runs the page in a real browser (playwright-core + system Chrome); skipped when either is unavailable.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "rmst-meta.html"
HARNESS = Path(__file__).resolve().parent / "b5_page_chrome.cjs"
NODE = shutil.which("node")
CHROME = os.environ.get("B5_CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe")
R_BC_REML = 1.4076923076923076  # metafor 5.2.1 REML on (0.8, 0.5), (2.1, 0.6)


def _page(csv: str, tmp_path):
    if NODE is None or not Path(CHROME).exists():
        pytest.skip("node or Chrome not available")
    pw = os.environ.get("B5_PLAYWRIGHT_CORE", "playwright-core")
    if subprocess.run([NODE, "-e", f"require({json.dumps(pw)})"], capture_output=True).returncode != 0:
        pytest.skip("playwright-core not resolvable (set B5_PLAYWRIGHT_CORE)")
    f = tmp_path / "in.csv"
    f.write_text(csv, encoding="utf-8")
    res = subprocess.run([NODE, str(HARNESS), str(PAGE), str(f)], capture_output=True, text=True, timeout=1800, check=False)
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out["pageErrors"] == [], out
    return out


def test_decimal_comma_row_not_imported_with_shifted_columns(tmp_path):
    out = _page("study,diff,se\nA,1,2,0.4\nB,0.8,0.5\nC,2.1,0.6", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_BC_REML) < 1e-9, out
    assert "A" in out["csvWarn"] and "column" in out["csvWarn"].lower(), out


def test_decimal_comma_in_first_row_does_not_switch_mode(tmp_path):
    out = _page("study,diff,se,tau\nA,1,2,0,4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["mode"] == "diff", out
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert out["meta"]["diffs"] == [0.8, 2.1] and out["meta"]["ses"] == [0.5, 0.6], out
    assert "A" in out["csvWarn"], out


def test_declared_extra_column_and_trailing_empty_cell_still_import(tmp_path):
    out = _page("study,diff,se,tau,note\nA,1.2,0.4,12,x\nB,0.8,0.5,12,\nC,2.1,0.6,12,z,", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["A", "B", "C"], out
    assert out["csvWarn"].strip() == "", out


def test_headerless_file_uses_the_common_row_length(tmp_path):
    out = _page("A,1,2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["mode"] == "diff" and out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
