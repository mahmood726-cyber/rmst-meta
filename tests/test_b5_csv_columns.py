"""B5: CSV rows with more cells than the header must not be imported with shifted columns.

Defect on master 439db8a: the import split each line on commas and read cells by position without checking the column
count, and chose the input mode from the first data row's cell count. A decimal comma ("1,2" for 1.2) adds a cell, so
  * "study,diff,se / A,1,2,0.4" imported A as diff = 1, SE = 2 and tau* = 0.4 and pooled it;
  * "study,diff,se,tau / A,1,2,0,4,12" (6 cells) switched the whole file to two-arm mode and misread every row.
Fix: with a header, the expected cell count is the header's and a row with non-empty cells beyond it is not imported
(named in a warning under the Import button). Without a header nothing says what the schema is, so every row must have
the same number of fields (empty fields included: "A,11.2,0.6,9.4,0.5," is a two-arm row with a blank tau*); if they do
not agree the import is refused as a whole rather than guessing from the majority.
Reference: R 4.6.0 / metafor 5.2.1, rma(yi, sei, method = "REML") on rows B and C: estimate 1.4076923076923076.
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
R_BC_REML = 1.4076923076923076  # metafor 5.2.1 REML on (0.8, 0.5), (2.1, 0.6)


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


def test_declared_extra_column_and_empty_last_field_still_import(tmp_path):
    # rows with exactly as many fields as the header, the last one empty or not, are imported
    out = _page("study,diff,se,tau,note\nA,1.2,0.4,12,x\nB,0.8,0.5,12,\nC,2.1,0.6,12,z", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["A", "B", "C"], out
    assert out["csvWarn"].strip() == "", out


# Rule (review round 3): a data row with MORE fields than the header is not imported, whether the extra fields are
# empty or not ("A,1,2,0.4," under study,diff,se,tau is a decimal comma that shifted the row, not a trailing comma).
# A row with FEWER fields than the header is imported; the missing trailing columns are read as empty (tau* blank),
# and a row missing a required value (effect or SE) is then left out by the existing validity check.
R_ABC_REML = 1.2810038031105095  # metafor 5.2.1 REML (threshold 1e-12) on (1.2, 0.4), (0.8, 0.5), (2.1, 0.6)


def test_trailing_separator_beyond_the_header_is_not_imported(tmp_path):
    out = _page("study,diff,se,tau,note\nA,1.2,0.4,12,x\nB,0.8,0.5,12,\nC,2.1,0.6,12,z,", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["A", "B"], out
    assert "C (6 columns)" in out["csvWarn"], out


def test_decimal_comma_with_trailing_empty_field_is_not_imported(tmp_path):
    # the shifted row has 5 fields under a 4-field header; dropping the empty one made it look like a valid row
    out = _page("study,diff,se,tau\nA,1,2,0.4,\nB,0.8,0.5,\nC,2.1,0.6,", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_BC_REML) < 1e-9, out
    assert "A (5 columns)" in out["csvWarn"], out


def test_tsv_decimal_comma_with_trailing_empty_field_is_not_imported(tmp_path):
    # with one delimiter per file (tab here) the row keeps its 4 fields and '1,2' is reported as not a number
    out = _page("study\tdiff\tse\ttau\nA\t1,2\t0.4\t\nB\t0.8\t0.5\t\nC\t2.1\t0.6\t", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_BC_REML) < 1e-9, out
    assert "A (not a number: '1,2')" in out["csvWarn"], out


# Review round 4: a file uses ONE delimiter, taken from its first line (tab if that line contains a tab, else comma;
# the page does not support semicolons). Splitting every line on both tab and comma let a TSV decimal comma split a
# cell in two, so 'A<TAB>1,2<TAB>0.4' (tau omitted) looked like a 4-field row and was read as diff 1, SE 2, tau* 0.4.
# A numeric cell that is not a complete number now leaves its row out, and the row is named in the warning.


def test_tsv_decimal_comma_with_tau_omitted_is_not_split(tmp_path):
    out = _page("study\tdiff\tse\ttau\nA\t1,2\t0.4\nB\t0.8\t0.5\nC\t2.1\t0.6", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_BC_REML) < 1e-9, out
    assert "A (not a number: '1,2')" in out["csvWarn"], out


def test_csv_row_with_a_malformed_number_is_named(tmp_path):
    out = _page("study,diff,se,tau\nA,1.2abc,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert "A (not a number: '1.2abc')" in out["csvWarn"], out


def test_plain_tsv_and_tsv_with_tau_omitted_still_import(tmp_path):
    out = _page("study\tdiff\tse\ttau\nA\t1.2\t0.4\nB\t0.8\t0.5\nC\t2.1\t0.6", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["A", "B", "C"], out
    assert abs(out["meta"]["est"] - R_ABC_REML) < 1e-9 and out["csvWarn"].strip() == "", out
    out = _page("study\tdiff\tse\ttau\nA\t1.2\t0.4\t12\nB\t0.8\t0.5\t12\nC\t2.1\t0.6\t12", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["A", "B", "C"], out
    assert out["meta"]["taus"] == [12, 12, 12] and out["csvWarn"].strip() == "", out


def test_semicolon_file_is_not_read_as_numbers(tmp_path):
    # semicolons are not a supported delimiter: such a file must not produce numbers from comma-split fragments
    out = _page("study;diff;se;tau\nA;1,2;0,4;12\nB;0,8;0,5;12\nC;2,1;0,6;12", tmp_path)
    assert out["meta"] is None, out


def test_rows_with_fewer_fields_than_the_header_are_imported(tmp_path):
    out = _page("study,diff,se,tau\nA,1.2,0.4\nB,0.8,0.5\nC,2.1,0.6", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["A", "B", "C"], out
    assert out["meta"]["taus"] == [None, None, None], out
    assert abs(out["meta"]["est"] - R_ABC_REML) < 1e-9, out
    assert out["csvWarn"].strip() == "", out


R_TWOARM_REML = 2.3382352941176467  # metafor 5.2.1 REML (threshold 1e-12) on (1.8, sqrt(0.61)), (2.7, sqrt(0.41)); tau2 = 0


def test_headerless_rows_that_disagree_are_refused(tmp_path):
    out = _page("A,1,2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["meta"] is None, out
    assert "header" in out["csvWarn"].lower(), out


def test_headerless_malformed_majority_is_refused(tmp_path):
    # decimal commas in the MAJORITY of rows: a majority vote takes 5 columns and imports A as (1, 2) and B as (0, 8)
    out = _page("A,1,2,0.4,12\nB,0,8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["meta"] is None, out
    assert "header" in out["csvWarn"].lower(), out


def _assert_two_arm_blank_tau(out):
    assert out["mode"] == "twoarm", out
    m = out["meta"]
    assert m is not None and m["names"] == ["A", "B"] and m["taus"] == [None, None], out
    assert all(abs(a - b) < 1e-12 for a, b in zip(m["diffs"], [1.8, 2.7])), out
    assert all(abs(a - b) < 1e-12 for a, b in zip(m["ses"], [0.61 ** 0.5, 0.41 ** 0.5])), out
    assert abs(m["est"] - R_TWOARM_REML) < 1e-9, out
    assert out["csvWarn"].strip() == "", out


def test_headerless_two_arm_rows_with_blank_tau_stay_two_arm(tmp_path):
    _assert_two_arm_blank_tau(_page("A,11.2,0.6,9.4,0.5,\nB,12.3,0.5,9.6,0.4,", tmp_path))


def test_header_with_empty_last_name_keeps_its_column(tmp_path):
    # an empty trailing header name is still a column: six header fields = two-arm, not difference mode
    _assert_two_arm_blank_tau(_page("study,r1,se1,r2,se2,\nA,11.2,0.6,9.4,0.5,\nB,12.3,0.5,9.6,0.4,", tmp_path))


def test_headerless_tsv_with_blank_tau_keeps_the_last_rows_trailing_tab(tmp_path):
    # trimming the whole paste removed the last row's trailing tab, so identical six-field rows counted (5, 6)
    _assert_two_arm_blank_tau(_page("A\t11.2\t0.6\t9.4\t0.5\t\nB\t12.3\t0.5\t9.6\t0.4\t", tmp_path))


def test_header_tsv_with_blank_tau(tmp_path):
    _assert_two_arm_blank_tau(_page("study\tr1\tse1\tr2\tse2\ttau\nA\t11.2\t0.6\t9.4\t0.5\t\nB\t12.3\t0.5\t9.6\t0.4\t", tmp_path))
