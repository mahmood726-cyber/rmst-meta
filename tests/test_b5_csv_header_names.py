"""B5: CSV header names decide the columns; a blank required cell is named, including in a headerless first row.

(a) The import chose the input mode from the column count and read every column by position, ignoring the header's
    names. A header in another order ("study,se,rmst_diff,tau", or two-arm columns with control before experimental)
    was read positionally and silently gave wrong numbers (SE read as the effect, or the difference's sign flipped).
    Requirement: with a header, columns are mapped by recognised names; a header whose names cannot be mapped (unknown,
    duplicated, or a partial two-arm set) is refused with a message naming the columns. Never guess silently.
(b) A headerless first row with a blank second cell ("A,,0.4,12") was taken as a header, so study A vanished without a
    word. More generally an empty required cell (effect or SE) was imported and then dropped silently by the analysis.
    Requirement: the row is data, it is not imported, and the empty field is named like any other bad cell.
References: R 4.6.0 / metafor 5.2.1 rma(yi, sei, method = "REML", control = list(threshold = 1e-12)):
  (1.2, 0.4), (0.8, 0.5), (2.1, 0.6)                          1.2810038031105095   (R_ABC, as in test_b5_csv_columns.py)
  (0.8, 0.5), (2.1, 0.6)                                       1.4076923076923076   (R_BC)
  two-arm (11.2 - 9.4, sqrt(0.61)), (12.3 - 9.6, sqrt(0.41))  2.3382352941176467   (R_TWOARM)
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
R_ABC = 1.2810038031105095
R_BC = 1.4076923076923076
R_TWOARM = 2.3382352941176467


def _page(csv: str, tmp_path):
    if NODE is None or not Path(CHROME).exists():
        pytest.skip("node or Chrome not available (set CHROME_PATH)")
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


def _assert_abc(out):
    m = out["meta"]
    assert out["mode"] == "diff" and m is not None and m["names"] == ["A", "B", "C"], out
    assert m["diffs"] == [1.2, 0.8, 2.1] and m["ses"] == [0.4, 0.5, 0.6] and m["taus"] == [12, 12, 12], out
    assert abs(m["est"] - R_ABC) < 1e-9 and out["csvWarn"].strip() == "", out


# ---------- (a) header names decide the columns ----------

def test_difference_header_in_another_order(tmp_path):
    _assert_abc(_page("study,se,rmst_diff,tau\nA,0.4,1.2,12\nB,0.5,0.8,12\nC,0.6,2.1,12", tmp_path))


def test_difference_header_with_tau_first(tmp_path):
    _assert_abc(_page("tau,study,SE_diff,RMST_diff\n12,A,0.4,1.2\n12,B,0.5,0.8\n12,C,0.6,2.1", tmp_path))


def _assert_two_arm(out):
    m = out["meta"]
    assert out["mode"] == "twoarm" and m is not None and m["names"] == ["A", "B"], out
    assert all(abs(a - b) < 1e-12 for a, b in zip(m["diffs"], [1.8, 2.7])), out
    assert all(abs(a - b) < 1e-12 for a, b in zip(m["ses"], [0.61 ** 0.5, 0.41 ** 0.5])), out
    assert abs(m["est"] - R_TWOARM) < 1e-9 and out["csvWarn"].strip() == "", out


def test_two_arm_header_control_first(tmp_path):
    # positional reading took control as experimental: the difference's sign flipped
    _assert_two_arm(_page("Study,RMST_ctrl,SE_ctrl,RMST_exp,SE_exp,Tau\nA,9.4,0.5,11.2,0.6,24\nB,9.6,0.4,12.3,0.5,24", tmp_path))


def test_two_arm_header_ses_first(tmp_path):
    _assert_two_arm(_page("study,se1,se2,rmst1,rmst2,tau\nA,0.6,0.5,11.2,9.4,24\nB,0.5,0.4,12.3,9.6,24", tmp_path))


def test_documented_header_names_still_work(tmp_path):
    # the names the page itself documents above the CSV box
    _assert_two_arm(_page("Study,RMST_exp,SE_exp,RMST_ctrl,SE_ctrl,Tau\nA,11.2,0.6,9.4,0.5,24\nB,12.3,0.5,9.6,0.4,24", tmp_path))
    _assert_abc(_page("Study,RMST_diff,SE_diff,Tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path))


def test_unrecognised_header_is_refused_and_named(tmp_path):
    out = _page("study,foo,bar,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["meta"] is None, out
    assert "'foo'" in out["csvWarn"] and "'bar'" in out["csvWarn"] and "Nothing imported" in out["csvWarn"], out


def test_duplicated_role_is_refused_and_named(tmp_path):
    out = _page("study,se,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["meta"] is None, out
    assert "Nothing imported" in out["csvWarn"] and "'se'" in out["csvWarn"], out


def test_partial_two_arm_header_is_refused(tmp_path):
    # six columns used to switch to two-arm mode by count alone; here one arm's SE is missing
    out = _page("study,rmst1,se1,rmst2,note,tau\nA,11.2,0.6,9.4,0.5,24\nB,12.3,0.5,9.6,0.4,24", tmp_path)
    assert out["meta"] is None, out
    assert "Nothing imported" in out["csvWarn"] and "'note'" in out["csvWarn"], out


# ---------- (b) blank required cells, including a headerless first row ----------

def test_headerless_first_row_blank_second_cell_is_named(tmp_path):
    out = _page("A,,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["mode"] == "diff" and out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_BC) < 1e-9, out
    assert "A (empty: RMST difference)" in out["csvWarn"], out


def test_headerless_two_arm_first_row_blank_second_cell_is_named(tmp_path):
    out = _page("A,,0.6,9.4,0.5,24\nB,11.2,0.6,9.4,0.5,24\nC,12.3,0.5,9.6,0.4,24", tmp_path)
    assert out["mode"] == "twoarm" and out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_TWOARM) < 1e-9, out
    assert "A (empty: RMST exp)" in out["csvWarn"], out


def test_blank_required_cell_under_a_header_is_named(tmp_path):
    out = _page("study,diff,se,tau\nA,1.2,,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_BC) < 1e-9, out
    assert "A (empty: SE of the difference)" in out["csvWarn"], out


def test_blank_tau_is_still_imported(tmp_path):
    # tau* is optional: an empty tau* is a missing horizon, decided by the analysis (test_b5_horizon_unknown.py)
    out = _page("study,diff,se,tau\nA,1.2,0.4,\nB,0.8,0.5,\nC,2.1,0.6,", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["A", "B", "C"], out
    assert abs(out["meta"]["est"] - R_ABC) < 1e-9 and out["csvWarn"].strip() == "", out
