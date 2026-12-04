"""B5 bundle blockers in rmst-meta (P37 open defects, reported in the P37 validation and KNOWN_BUGS section 1b).

1. Egger's test on effects with zero residual variance (e.g. three identical effects with SEs 1, 2, 3): the regression
   fits exactly, so t = 0/0 is undefined. The page returned numbers (t 0.3642, p 0.7776 in the validation corpus) and
   R metafor::regtest returns rounding noise. Requirement: the page refuses the test and says why.
2. The Report tab's results-table line "Q(k-1) = ..., p = ..." printed the pooled-effect z-test p-value (pStr) as
   the heterogeneity p-value ("Q(5) = 6.75, p < 0.001" where p(Q) = 0.2394). Requirement: it prints p(Q).
Reference values: R 4.6.0 / metafor 5.2.1 (see test_p37_rmst_exactness.py for Y, S and p(Q)).
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "rmst-meta.html"
NODE = shutil.which("node")
RSCRIPT = shutil.which("Rscript")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")

Y = [2.45, 1.32, 2.29, 2.83, 1.47, 1.52]
S = [0.67, 0.46, 0.49, 0.585, 0.465, 0.545]
R_PQ = 0.23936098121996377   # metafor 5.2.1, R 4.6.0 (test_p37_rmst_exactness.py)


def _stats(expr: str):
    html = PAGE.read_text(encoding="utf-8")
    i = html.rindex("/*", 0, html.index("   Statistical Functions"))
    j = html.rindex("/*", 0, html.index("   Run Analysis"))
    res = subprocess.run([NODE, "-e", html[i:j] + f"\nconsole.log(JSON.stringify({expr}));"],
                         capture_output=True, text=True, timeout=60, check=False)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


# Runs every inline script of the page against a stub DOM (no linkedom needed) and then `expr`.
STUB = r"""
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync(process.argv[1], 'utf8');
const els = {};
function el(id) { if (!els[id]) els[id] = new Proxy({ id, innerHTML: '', textContent: '', value: '', style: {}, dataset: {},
  classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } }, children: [], options: [],
  addEventListener() {}, removeEventListener() {}, setAttribute() {}, getAttribute() { return null; }, appendChild() {},
  querySelector() { return null; }, querySelectorAll() { return []; }, closest() { return null; }, focus() {}, click() {},
  getContext() { return null; } }, { get(t, p) { return p in t ? t[p] : (typeof p === 'string' ? undefined : undefined); } });
  return els[id]; }
const document = { readyState: 'complete', body: el('body'), documentElement: el('html'), getElementById: el,
  createElement: (t) => el('<' + t + '>' + Math.random()), createElementNS: (n, t) => el('<' + t + '>' + Math.random()),
  querySelector: (s) => el('qs:' + s), querySelectorAll: () => [], addEventListener() {}, removeEventListener() {} };
const sb = { document, console: { log() {}, warn() {}, error() {} }, Math, JSON, Number, String, Array, Object, isFinite,
  parseFloat, parseInt, isNaN, Date, RegExp, Error, Promise, setTimeout() { return 0; }, clearTimeout() {},
  localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} },
  matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }), navigator: {},
  location: { href: 'http://127.0.0.1/rmst-meta.html', hash: '' }, Blob: class {}, URL: { createObjectURL: () => '', revokeObjectURL() {} },
  XMLSerializer: class { serializeToString() { return ''; } } };
sb.window = sb; sb.self = sb;
const ctx = vm.createContext(sb);
for (const m of html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi)) vm.runInContext(m[1], ctx);
sb.__els = els;
process.stdout.write(JSON.stringify(vm.runInContext(process.argv[2], ctx)));
"""


def _page(expr: str):
    res = subprocess.run([NODE, "-e", STUB, str(PAGE), expr], capture_output=True, text=True, timeout=120, check=False)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_egger_refuses_zero_residual_variance():
    got = _stats("eggerTest([1, 1, 1], [1, 2, 3])")
    assert got is not None and got.get("refused") is True, got
    assert "residual" in got.get("reason", ""), got


def test_egger_refuses_all_zero_effects():
    got = _stats("eggerTest([0, 0, 0, 0], [1, 2, 3, 4])")
    assert got is not None and got.get("refused") is True, got


def test_egger_refuses_corpus_identical_effects():
    # P37 validation corpus probe P6-identical/diff: effects 5, 5, 5 with SEs 1, 2, 3 (the page printed t 0.3642,
    # p 0.7776 there before the B5 fix). Its residual sum of squares is pure rounding (7.9e-31).
    got = _stats("eggerTest([5, 5, 5], [1, 2, 3])")
    assert got is not None and got.get("refused") is True, got


def test_egger_refusal_reports_sse_against_the_rounding_floor():
    for expr in ("eggerTest([5, 5, 5], [1, 2, 3])", "eggerTest([1, 1, 1], [1, 2, 3])", "eggerTest([0, 0, 0, 0], [1, 2, 3, 4])"):
        got = _stats(expr)
        assert got.get("refused") is True and got["sse"] <= got["sseFloor"], (expr, got)


# Review finding on PR #16: the first refusal rule (sse <= 1e-20 * Szz) also refused effects that differ in the 11th
# digit, where the statistic is well defined. Exact rational arithmetic gives t = -1/21 (df 1); R 4.6.0
# lm(I(y/se) ~ I(1/se)) gives t = -0.0476332 and metafor 5.2.1 regtest(rma(method = "FE"), model = "lm") -0.0476108,
# neither with a warning (both carry ~4 significant digits: the residuals are ~1e-11 relative).
NEAR_Y, NEAR_S = [1, 1.00000000001, 0.99999999999], [1, 2, 3]
R_LM_T_NEAR = -0.047633181442746614


def test_egger_computed_when_effects_differ_beyond_rounding():
    got = _stats(f"eggerTest({NEAR_Y}, {NEAR_S})")
    assert got is not None and not got.get("refused"), got
    assert got["sse"] > got["sseFloor"], got
    assert abs(got["t"] - (-1 / 21)) <= 1e-3 * (1 / 21), got
    assert abs(got["t"] - R_LM_T_NEAR) <= 1e-3 * abs(R_LM_T_NEAR), got
    assert 0.9 < got["pValue"] < 1, got


@pytest.mark.skipif(RSCRIPT is None, reason="Rscript not installed")
def test_r_computes_egger_when_effects_differ_beyond_rounding():
    # live R: the hardcoded R value above, and the page's t, against lm(z ~ I(1/se)) on the same input
    code = ("y <- c(1, 1.00000000001, 0.99999999999); se <- c(1, 2, 3);"
            " cat(sprintf('%.17g\\n', summary(lm(I(y/se) ~ I(1/se)))$coefficients[1, 3]))")
    res = subprocess.run([RSCRIPT, "--vanilla", "-e", code], capture_output=True, text=True, timeout=300, check=False)
    t_r = float(res.stdout.split()[0])
    assert abs(t_r - R_LM_T_NEAR) <= 1e-9 * abs(R_LM_T_NEAR), res.stdout
    got = _stats(f"eggerTest({NEAR_Y}, {NEAR_S})")
    assert not got.get("refused") and abs(got["t"] - t_r) <= 1e-3 * abs(t_r), (got, t_r)


def test_egger_still_computed_on_real_data():
    got = _stats(f"eggerTest({Y}, {S})")
    assert not got.get("refused") and abs(got["t"] - 1.8288357022612605) <= 1e-9 * 1.83, got


def test_report_results_table_prints_heterogeneity_p():
    expr = (f"(function(){{ var st = {Y}.map(function(y, i){{ return {{ name: 'S' + (i + 1), diff: y, seDiff: {S}[i] }}; }});"
            f" var m = remlMeta({Y}, {S}); m.dl = dlMeta({Y}, {S}); m.studies = st; m.loo = leaveOneOut(st);"
            f" m.tauSens = tauSensitivity(st); var eg = eggerTest({Y}, {S}); m.egger = eg && !eg.refused ? eg : null;"
            f" renderReport(m); return __els['resultsTableWrap'].innerHTML; }})()")
    tbl = _page(expr)
    assert "Q(5) = 6.76, p = %.4f" % R_PQ in tbl, tbl[-600:]
    assert "Q(5) = 6.76, p < 0.001" not in tbl


def test_identical_effects_show_a_refusal_not_numbers():
    expr = ("(function(){ var y = [1, 1, 1], s = [1, 2, 3]; var st = y.map(function(v, i){ return { name: 'S' + (i + 1),"
            " diff: v, seDiff: s[i] }; }); var m = remlMeta(y, s); m.dl = dlMeta(y, s); m.studies = st; m.loo = leaveOneOut(st);"
            " m.tauSens = tauSensitivity(st); var eg = eggerTest(y, s); m.egger = eg && !eg.refused ? eg : null;"
            " m.eggerRefusal = eg && eg.refused ? eg.reason : null; renderReport(m);"
            " return __els['resultsTableWrap'].innerHTML; })()")
    tbl = _page(expr)
    assert "not computed" in tbl and "t(1) =" not in tbl, tbl[-400:]


@pytest.mark.skipif(RSCRIPT is None, reason="Rscript not installed")
def test_r_confirms_the_egger_statistic_is_undefined_there():
    # R comparison: the Egger regression of z = y/se on 1/se for identical effects has residual SE at rounding level,
    # so any t R prints is noise; on the corpus data the same regression has a real residual SE.
    code = ("z <- c(1,1,1)/c(1,2,3); p <- 1/c(1,2,3); s0 <- summary(lm(z ~ p))$sigma;"
            f" y <- c({', '.join(map(str, Y))}); se <- c({', '.join(map(str, S))}); s1 <- summary(lm(I(y/se) ~ I(1/se)))$sigma;"
            " cat(sprintf('%.3e %.6f\\n', s0, s1))")
    res = subprocess.run([RSCRIPT, "--vanilla", "-e", code], capture_output=True, text=True, timeout=300, check=False)
    s0, s1 = map(float, res.stdout.split())
    assert s0 < 1e-12 and s1 > 0.1, res.stdout
