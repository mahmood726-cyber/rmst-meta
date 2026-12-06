'use strict';
// Three-engine check of the B5 fixes in rmst-meta.html (Chrome, Firefox, WebKit) through the page's own CSV import
// and Run buttons.   node tests/engines_b5.cjs <baseUrl> [playwright-core path]
// Needs a static server for the repository root; Firefox and WebKit from PLAYWRIGHT_BROWSERS_PATH.
// 1. Worked-example PFS differences (diff mode): the Report results-table heterogeneity line prints p(Q) = 0.2394
//    (R 4.6.0 / metafor 5.2.1: 0.23936098121996377), and the Egger card shows t = 1.829, p = 0.1414.
// 2. Three identical effects (SE 1, 2, 3): the Egger card and the Report line say "not computed"; no t or p shown.
//    Same for the P37 corpus probe P6-identical/diff (5, 5, 5; SE 1, 2, 3).
// 3. Effects 1, 1.00000000001, 0.99999999999 (SE 1, 2, 3): computed, t = -0.048 (exact -1/21; R lm -0.0476332),
//    p = 0.9697.
const [base, pwPath] = process.argv.slice(2);
const { chromium, firefox, webkit } = require(pwPath || 'playwright-core');
const URL0 = base.replace(/\/+$/, '') + '/rmst-meta.html';
const Y = [2.45, 1.32, 2.29, 2.83, 1.47, 1.52], S = [0.67, 0.46, 0.49, 0.585, 0.465, 0.545];
const CSV_PFS = 'study,diff,se,tau\n' + Y.map((y, i) => `S${i + 1},${y},${S[i]},12`).join('\n');
const CSV_SAME = 'study,diff,se,tau\nA,1,1,12\nB,1,2,12\nC,1,3,12';
const CSV_CORPUS = 'study,diff,se,tau\nsame 1,5,1,12\nsame 2,5,2,12\nsame 3,5,3,12';
const CSV_NEAR = 'study,diff,se,tau\nA,1,1,12\nB,1.00000000001,2,12\nC,0.99999999999,3,12';
// 4. y = se + 1 (2, 3, 4; SE 1, 2, 3): z = 1 + 1/se exactly, intercept 1, residual 0: refused, t is 1/0 (not 0/0).
//    R 4.6.0 lm: intercept 1, SE 1.5e-16, R^2 = 1; metafor regtest(model = "lm") zval Inf.
const CSV_LINE = 'study,diff,se,tau\nA,2,1,12\nB,3,2,12\nC,4,3,12';

async function run(page, csv) {
  await page.goto(URL0);   // fresh page: after Run the page switches to the forest tab and hides the CSV box
  await page.fill('#csv-area', csv);
  await page.click('#importCsvBtn');
  await page.click('#runAnalysis');
  return page.evaluate(() => ({ report: document.getElementById('resultsTableWrap').innerText,
    egger: document.getElementById('eggerResult').innerText,
    eggerShown: document.getElementById('eggerCard').style.display !== 'none' }));
}

// ENGINES=chrome,firefox,webkit (any subset; default all). An unknown name, or a filter that leaves nothing to run,
// exits 2: a run in which no engine executed must not report success.
const KNOWN = ['chrome', 'firefox', 'webkit'];
const wanted = process.env.ENGINES ? process.env.ENGINES.split(',').map(s => s.trim()).filter(Boolean) : KNOWN;
const unknown = wanted.filter(n => !KNOWN.includes(n));
if (unknown.length || !wanted.length) {
  console.error('ENGINES: unknown or empty engine list ' + JSON.stringify(process.env.ENGINES) + '; known: ' + KNOWN.join(','));
  process.exit(2);
}

(async () => {
  let bad = 0, ran = 0;
  for (const [name, bt, opts] of [
    ['chrome', chromium, { executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' }],
    ['firefox', firefox, {}], ['webkit', webkit, {}]]) {
    if (!wanted.includes(name)) continue;
    ran++;
    const browser = await bt.launch({ headless: true, timeout: 900000, ...opts });
    const res = { engine: name, version: browser.version(), checks: 0, pass: 0, fails: [] };
    const ok = (c, w) => { res.checks++; if (c) res.pass++; else res.fails.push(w); };
    const page = await browser.newPage();
    page.setDefaultTimeout(900000); page.setDefaultNavigationTimeout(900000);
    const errs = []; page.on('pageerror', e => errs.push(e.message));
    await page.goto(URL0);
    const a = await run(page, CSV_PFS);
    ok(a.report.includes('Q(5) = 6.76, p = 0.2394'), 'heterogeneity line: ' + a.report.replace(/\s+/g, ' ').slice(-400));
    ok(!a.report.includes('Q(5) = 6.76, p < 0.001'), 'pooled p printed as p(Q)');
    ok(/1\.829/.test(a.egger) && /0\.1414/.test(a.egger), 'Egger on real data: ' + a.egger.replace(/\s+/g, ' '));
    const b = await run(page, CSV_SAME);
    ok(b.eggerShown && /not computed/i.test(b.egger) && !/NaN/.test(b.egger), 'Egger card on identical effects: ' + b.egger.replace(/\s+/g, ' '));
    ok(/Egger's test not computed/.test(b.report) && !/t\(1\) =/.test(b.report), 'report on identical effects: ' + b.report.replace(/\s+/g, ' ').slice(-300));
    const c = await run(page, CSV_CORPUS);
    ok(c.eggerShown && /not computed/i.test(c.egger) && !/NaN/.test(c.egger), 'Egger card on corpus 5, 5, 5: ' + c.egger.replace(/\s+/g, ' '));
    const d = await run(page, CSV_NEAR);
    ok(d.eggerShown && !/not computed/i.test(d.egger) && /-0\.048/.test(d.egger) && /0\.9697/.test(d.egger), 'Egger card on effects differing in the 11th digit: ' + d.egger.replace(/\s+/g, ' '));
    // B5 follow-up: y = se + 1 is fitted exactly with intercept 1, so t = 1/0; the refusal must not say 0/0
    const e = await run(page, CSV_LINE);
    ok(e.eggerShown && /not computed/i.test(e.egger) && /standard error/.test(e.egger) && !/0\/0/.test(e.egger) && !/NaN|Infinity/.test(e.egger), 'Egger card on y = se + 1: ' + e.egger.replace(/\s+/g, ' '));
    ok(/Egger's test not computed/.test(e.report) && !/0\/0/.test(e.report) && !/t\(1\) =/.test(e.report), 'report on y = se + 1: ' + e.report.replace(/\s+/g, ' ').slice(-300));
    ok(!/0\/0/.test(b.egger) && /standard error/.test(b.egger), 'Egger card on identical effects wording: ' + b.egger.replace(/\s+/g, ' '));
    ok(errs.length === 0, 'page errors: ' + errs.join('; '));
    await browser.close();
    if (res.fails.length) bad++;
    console.log(JSON.stringify(res));
  }
  if (!ran) { console.error('no engine ran'); process.exit(2); }
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
