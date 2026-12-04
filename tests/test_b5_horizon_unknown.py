"""B5: a study with no horizon tau* must not be pooled silently with studies at a stated horizon.

Defect on master 439db8a: the common-horizon guard (aed1cc3) collected only the non-missing tau* values, so
"A,1.2,0.4,12 / B,0.8,0.5,12 / C,2.1,0.6,(blank)" passed the guard and C was pooled with A and B (k = 3, REML 1.2810)
although nothing shows that C's RMST difference is at 12 months. RMST differences at different horizons are not
comparable, and a missing horizon cannot be assumed equal to the others.
Fix: when some rows state tau* and others do not, the page refuses to pool and names the rows without a horizon.
A file in which no row states tau* is still pooled (the user has given no horizon to compare).
A refused run also clears the previous run's forest plot, analysis, report and export buttons (refusing only cleared
lastResults, so stale results stayed on screen and exportable).
Runs the page in a real browser (playwright-core + Chrome from CHROME_PATH / B5_CHROME, default the Windows system Chrome);
skipped when either is unavailable, e.g. on Linux CI without CHROME_PATH.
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
CHROME = os.environ.get("CHROME_PATH") or os.environ.get("B5_CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe")


def _require_browser():
    if NODE is None or not Path(CHROME).exists():
        pytest.skip("node or Chrome not available (set CHROME_PATH)")
    pw = os.environ.get("B5_PLAYWRIGHT_CORE", "playwright-core")
    if subprocess.run([NODE, "-e", f"require({json.dumps(pw)})"], capture_output=True).returncode != 0:
        pytest.skip("playwright-core not resolvable (set B5_PLAYWRIGHT_CORE)")


def _page(csv: str, tmp_path):
    _require_browser()
    f = tmp_path / "in.csv"
    f.write_text(csv, encoding="utf-8")
    res = subprocess.run([NODE, str(HARNESS), str(PAGE), str(f)], capture_output=True, text=True, timeout=1800, check=False)
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out["pageErrors"] == [], out
    return out


def test_missing_horizon_not_pooled_with_stated_horizon(tmp_path):
    out = _page("study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,", tmp_path)
    assert out["meta"] is None, out
    assert "no time horizon" in out["dataErrors"].lower() and "C" in out["dataErrors"], out


def test_no_horizons_at_all_still_pooled(tmp_path):
    out = _page("study,diff,se\nA,1.2,0.4\nB,0.8,0.5\nC,2.1,0.6", tmp_path)
    assert out["meta"] is not None and out["meta"]["k"] == 3, out


def test_common_horizon_still_pooled(tmp_path):
    out = _page("study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["meta"] is not None and out["meta"]["k"] == 3, out


RERUN = Path(__file__).resolve().parent / "b5_rerun_chrome.cjs"
CLEARED = {"hasResults": False, "forestSvg": 0, "funnelSvg": 0, "forestEmpty": True, "analysisContent": False,
           "analysisEmpty": True, "reportContent": False, "reportEmpty": True, "forestExport": False, "funnelExport": False,
           "reportText": 0}


def _rerun(csv: str, row: int, tau: str, tmp_path):
    _require_browser()
    f = tmp_path / "rerun.csv"
    f.write_text(csv, encoding="utf-8")
    res = subprocess.run([NODE, str(RERUN), str(PAGE), str(f), str(row), tau], capture_output=True, text=True, timeout=1800,
                         check=False)
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip().splitlines()[-1])
    assert out["pageErrors"] == [], out
    assert out["first"]["hasResults"] and out["first"]["forestSvg"] == 1 and out["first"]["reportContent"], out
    return out


def test_refused_rerun_clears_previous_results_missing_horizon(tmp_path):
    # run valid data, blank one horizon, run again on the same page: the old forest plot, analysis, report and export
    # buttons must not stay on screen as if they described the current data
    out = _rerun("study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", 2, "", tmp_path)
    second = out["second"]
    assert "no time horizon" in second["dataErrors"].lower(), out
    assert {k: second[k] for k in CLEARED} == CLEARED, out


def test_refused_rerun_clears_previous_results_different_horizon(tmp_path):
    out = _rerun("study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", 2, "24", tmp_path)
    second = out["second"]
    assert "different time horizons" in second["dataErrors"].lower(), out
    assert {k: second[k] for k in CLEARED} == CLEARED, out
