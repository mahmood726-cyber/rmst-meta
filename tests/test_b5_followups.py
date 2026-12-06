"""B5 follow-ups (independent Codex review of PRs #16 and #17, both should-fix).

1. Egger refusal wording. eggerTest refuses when the residual sum of squares is at rounding level
   (sse <= (64 k eps max|z|)^2). The refusal said the test statistic is "0/0", but the numerator is the intercept,
   which need not be 0: for y = se + 1 (y 2, 3, 4; SE 1, 2, 3) the standardised effects are z = 1 + 1/se, the fit is
   exact with intercept 1, so t = 1/0. R 4.6.0 lm(I(y/se) ~ I(1/se)) on those data: intercept 1, its SE 1.5e-16
   (rounding), t 6.6e15, R^2 = 1; metafor 5.2.1 regtest(rma(method = "FE"), model = "lm"): zval Inf.
   Requirement: the same inputs are refused, and the reason says the standard error is zero, not "0/0".
2. Headerless CSV whose FIRST row has a malformed number ("A,NA,0.4,12"). The import took any first row whose second
   cell does not start with a number as a header, so row A vanished without being named (later rows with the same
   defect are named, PR #17). Requirement: a first row whose other cells are mostly numbers or number-like tokens
   (NA, 1.2abc, 1,2) is data and the bad cell is named; genuine headers still work.
   Reference: R 4.6.0 / metafor 5.2.1 rma(yi, sei, method = "REML") on rows B (0.8, 0.5) and C (2.1, 0.6):
   1.4076923076923076 (as in test_b5_csv_columns.py).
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
RSCRIPT = shutil.which("Rscript")
CHROME = os.environ.get("CHROME_PATH") or os.environ.get("B5_CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe")
R_BC_REML = 1.4076923076923076  # metafor 5.2.1 REML on (0.8, 0.5), (2.1, 0.6)
# metafor 5.2.1 REML (threshold 1e-12) on (12.3 - 9.6, sqrt(0.41)), (13.4 - 10.1, sqrt(0.85)); tau2 = 0
R_TWOARM_BC = 2.8952380952380952


def _stats(expr: str):
    if NODE is None:
        pytest.skip("node not installed")
    html = PAGE.read_text(encoding="utf-8")
    i = html.rindex("/*", 0, html.index("   Statistical Functions"))
    j = html.rindex("/*", 0, html.index("   Run Analysis"))
    res = subprocess.run([NODE, "-e", html[i:j] + f"\nconsole.log(JSON.stringify({expr}));"],
                         capture_output=True, text=True, timeout=60, check=False)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


# ---------- 1. Egger refusal wording ----------

LINE_Y, LINE_S = [2, 3, 4], [1, 2, 3]   # z = 1 + 1/se exactly: intercept 1, residual 0


def test_egger_refusal_with_nonzero_intercept_does_not_say_0_over_0():
    got = _stats(f"eggerTest({LINE_Y}, {LINE_S})")
    assert got is not None and got.get("refused") is True and got["sse"] <= got["sseFloor"], got
    reason = got["reason"]
    assert "0/0" not in reason, reason
    assert "standard error" in reason and "undefined" in reason and "residual" in reason, reason


def test_egger_refusal_wording_is_the_same_for_identical_effects():
    # the refusal set is unchanged: identical effects (intercept 0) are still refused, with the same accurate wording
    for y, s in (([1, 1, 1], [1, 2, 3]), ([5, 5, 5], [1, 2, 3]), ([0, 0, 0, 0], [1, 2, 3, 4])):
        got = _stats(f"eggerTest({y}, {s})")
        assert got.get("refused") is True and "0/0" not in got["reason"] and "standard error" in got["reason"], (y, got)


@pytest.mark.skipif(RSCRIPT is None, reason="Rscript not installed")
def test_r_fits_the_refused_line_exactly_with_a_nonzero_intercept():
    code = ("y <- c(2, 3, 4); se <- c(1, 2, 3); f <- suppressWarnings(summary(lm(I(y/se) ~ I(1/se))));"
            " cat(sprintf('%.17g %.17g %.17g %.17g\\n', f$coefficients[1, 1], f$coefficients[1, 2], f$sigma, f$r.squared))")
    res = subprocess.run([RSCRIPT, "--vanilla", "-e", code], capture_output=True, text=True, timeout=300, check=False)
    b0, se0, sigma, r2 = map(float, res.stdout.split())
    assert abs(b0 - 1) < 1e-12 and se0 < 1e-12 and sigma < 1e-12 and r2 == 1.0, res.stdout
    got = _stats(f"eggerTest({LINE_Y}, {LINE_S})")
    assert got.get("refused") is True, got


# ---------- 2. Malformed number in the first row of a headerless CSV ----------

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


def _assert_bc(out, bad):
    assert out["mode"] == "diff", out
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_BC_REML) < 1e-9, out
    assert f"A (not a number: '{bad}')" in out["csvWarn"], out


def test_headerless_first_row_na_is_named(tmp_path):
    _assert_bc(_page("A,NA,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path), "NA")


def test_headerless_first_row_word_among_numbers_is_named(tmp_path):
    _assert_bc(_page("A,abc,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path), "abc")


def test_headerless_tsv_first_row_na_is_named(tmp_path):
    _assert_bc(_page("A\tNA\t0.4\t12\nB\t0.8\t0.5\t12\nC\t2.1\t0.6\t12", tmp_path), "NA")


def test_headerless_first_row_trailing_junk_is_named(tmp_path):
    # control: a second cell that starts with a number was already read as data
    _assert_bc(_page("A,1.2abc,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path), "1.2abc")


def test_headerless_two_arm_first_row_na_is_named(tmp_path):
    out = _page("A,NA,0.6,9.4,0.5,24\nB,12.3,0.5,9.6,0.4,24\nC,13.4,0.7,10.1,0.6,24", tmp_path)
    assert out["mode"] == "twoarm", out
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
    assert abs(out["meta"]["est"] - R_TWOARM_BC) < 1e-9, out
    assert "A (not a number: 'NA')" in out["csvWarn"], out


@pytest.mark.parametrize("header", ["study,rmst_diff,se,tau", "Study,RMST_diff,SE_diff,Tau", "name,diff,se,tau",
                                    "study,diff,se,tau*", "Trial,Difference (months),SE,tau (months)"])
def test_genuine_headers_still_work(tmp_path, header):
    out = _page(header + "\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["mode"] == "diff" and out["meta"] is not None and out["meta"]["names"] == ["A", "B", "C"], out
    assert out["csvWarn"].strip() == "", out


def test_genuine_two_arm_header_still_works(tmp_path):
    out = _page("study,rmst1,se1,rmst2,se2,tau\nA,11.2,0.6,9.4,0.5,24\nB,12.3,0.5,9.6,0.4,24", tmp_path)
    assert out["mode"] == "twoarm" and out["meta"] is not None and out["meta"]["names"] == ["A", "B"], out
    assert out["csvWarn"].strip() == "", out


def test_header_whose_second_name_parses_as_infinity_is_a_header(tmp_path):
    # review (agy) on PR #19: parseFloat('Infinity_diff') is Infinity, which isNaN() lets through, so this header was
    # read as a data row and reported as "study (not a number: 'Infinity_diff', 'se', 'tau')"
    out = _page("study,Infinity_diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path)
    assert out["mode"] == "diff" and out["meta"] is not None and out["meta"]["names"] == ["A", "B", "C"], out
    assert out["csvWarn"].strip() == "", out


def test_headerless_first_row_infinity_is_named(tmp_path):
    # control: an infinite value in a headerless first row is data and is named (strictNum rejects it)
    _assert_bc(_page("A,Infinity,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12", tmp_path), "Infinity")
