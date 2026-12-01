"""Paper 37 (RMST meta-analysis validation vs metafor 5.2-1): exactness and input-safety tests for rmst-meta.html.

Defects found by the paper-37 gate on master d2f70cc (each test below fails there):
  1. normal quantile: Acklam approximation (relative error ~1e-9) -> CI limits off by >1e-9 for RMST in days;
  2. t quantile: 4-decimal table at p = 0.975 and a Cornish-Fisher expansion elsewhere -> HKSJ/PI limits off by ~1e-5;
     the t CDF was a bisection on that quantile -> Egger p-values off by up to 0.23;
  3. p(Q): Wilson-Hilferty approximation of the chi-squared tail (error ~3e-3);
  4. prediction interval used t(k-2) and required k >= 3; the stated convention (Cochrane Handbook v6.5, allmeta) is
     t(k-1), k >= 2;
  5. REML I2 was the Q-based DL formula; metafor reports the tau2-based I2 for REML;
  6. rows with different horizons tau* were pooled into one RMST difference without warning;
  7. CSV import used parseFloat, so "1.2abc" was imported as 1.2.
Reference values: R 4.6.0 / metafor 5.2-1, printed with %.17g. The statistical functions are taken verbatim from the
page's "Statistical Functions" block and run under Node; the page-level tests (6, 7) need linkedom on NODE_PATH and are
skipped otherwise.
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
HARNESS = Path(__file__).resolve().parent / "p37_page_harness.cjs"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")

Y = [2.45, 1.32, 2.29, 2.83, 1.47, 1.52]
S = [0.67, 0.46, 0.49, 0.585, 0.465, 0.545]
# R 4.6.0 / metafor 5.2-1 on (Y, S): see the module docstring
R = {
    "qnorm975": 1.9599639845400536,
    "qt975_1": 12.706204736174694,
    "qt975_3": 3.1824463052837078,
    "qt975_5": 2.5705818356363137,
    "qt9_7": 1.4149239276505086,
    "pnorm_m1.3": 0.096800484585610344,
    "Q": 6.75684741119872,
    "pQ": 0.23936098121996377,
    "DL_tau2": 0.096886853914796844,
    "REML_tau2": 0.095082480110977308,
    "REML_I2": 25.640923964109401,
    "REML_mu": 1.9036981430566522,
    "REML_ciLo": 1.4157120865056823,
    "REML_piLo": 0.88491700810442531,
    "REML_piHi": 2.9224792780088791,
    "adhoc_ciLo": 1.2607102892159101,
    "adhoc_ciHi": 2.5466859968973941,
    "egger_t": 1.8288357022612605,
    "egger_p": 0.14141856235891162,
}
REL = 1e-9


def _stats(expr: str):
    html = PAGE.read_text(encoding="utf-8")
    i = html.rindex("/*", 0, html.index("   Statistical Functions"))
    j = html.rindex("/*", 0, html.index("   Run Analysis"))
    script = html[i:j] + f"\nconsole.log(JSON.stringify({expr}));"
    res = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=60, check=False)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


def close(a, b, tol=REL):
    return abs(a - b) <= tol * max(1.0, abs(b))


def test_normal_quantile_exact():
    assert close(_stats("normalQuantile(0.975)"), R["qnorm975"], 1e-15)


def test_t_quantile_exact():
    got = _stats("[tQuantile(0.975, 1), tQuantile(0.975, 3), tQuantile(0.975, 5), tQuantile(0.9, 7)]")
    for g, want in zip(got, [R["qt975_1"], R["qt975_3"], R["qt975_5"], R["qt9_7"]]):
        assert close(g, want, 1e-12), (g, want)


def test_heterogeneity_p_value_exact():
    got = _stats(f"dlMeta({Y}, {S})")
    assert close(got["Q"], R["Q"]) and close(got["pQ"], R["pQ"]), (got["Q"], got["pQ"])


def test_reml_i2_hksj_and_prediction_interval_t_k_minus_1():
    got = _stats(f"remlMeta({Y}, {S})")
    assert close(got["tau2"], R["REML_tau2"], 1e-6)
    assert close(got["I2"], R["REML_I2"]), (got["I2"], R["REML_I2"])
    assert close(got["pi"][0], R["REML_piLo"]) and close(got["pi"][1], R["REML_piHi"]), got["pi"]
    assert close(got["hksj"]["ci"][0], R["adhoc_ciLo"]) and close(got["hksj"]["ci"][1], R["adhoc_ciHi"]), got["hksj"]


def test_prediction_interval_defined_at_k2():
    assert _stats("remlMeta([1.0, 2.0], [0.5, 0.6])")["pi"] is not None


def test_egger_p_value_exact():
    got = _stats(f"eggerTest({Y}, {S})")
    assert close(got["t"], R["egger_t"]) and close(got["pValue"], R["egger_p"]), (got["t"], got["pValue"])


def _page(csv: str, tmp_path):
    if subprocess.run([NODE, "-e", "require('linkedom')"], capture_output=True, env=os.environ).returncode != 0:
        pytest.skip("linkedom not resolvable (set NODE_PATH)")
    f = tmp_path / "in.csv"
    f.write_text(csv, encoding="utf-8")
    res = subprocess.run([NODE, str(HARNESS), str(PAGE), str(f)], capture_output=True, text=True, timeout=60, check=False)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


def test_mixed_horizons_not_pooled(tmp_path):
    out = _page("study,rmst_diff,se_diff,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,24\nD,0.5,0.45,24", tmp_path)
    assert out["meta"] is None and "horizon" in out["dataErrors"].lower(), out


def test_malformed_csv_number_excluded(tmp_path):
    out = _page("study,rmst_diff,se_diff,tau\nA,1.2abc,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12\nD,0.5,0.45e,12", tmp_path)
    assert out["meta"] is not None and out["meta"]["names"] == ["B", "C"], out
