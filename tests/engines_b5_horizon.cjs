'use strict';
// Three-engine check (Chrome, Firefox, WebKit) of the B5 missing-horizon guard in rmst-meta.html, through the page's
// own CSV import and Run buttons.   node tests/engines_b5_horizon.cjs <baseUrl> [playwright-core path]
// Needs a static server for the repository root; Firefox and WebKit from PLAYWRIGHT_BROWSERS_PATH.
// Reference for the controls: R 4.6.0 / metafor 5.2.1 REML on (1.2, 0.4), (0.8, 0.5), (2.1, 0.6), control threshold 1e-12: 1.2810038031105095 (tolerance 1e-6)
const [base, pwPath] = process.argv.slice(2);
const { chromium, firefox, webkit } = require(pwPath || 'playwright-core');
const URL0 = base.replace(/\/+$/, '') + '/rmst-meta.html';
const R_ABC = 1.2810038031105095;
const CASES = [
  ['C has no horizon', 'study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,', o => o.k === null && /^C has no time horizon/.test(o.err)],
  ['two without horizon', 'study,diff,se,tau\nA,1.2,0.4,\nB,0.8,0.5,12\nC,2.1,0.6,', o => o.k === null && /A, C have no time horizon/.test(o.err)],
  ['different horizons (existing guard)', 'study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,24', o => o.k === null && /different time horizons/.test(o.err)],
  ['no horizons at all (control)', 'study,diff,se\nA,1.2,0.4\nB,0.8,0.5\nC,2.1,0.6', o => o.k === 3 && Math.abs(o.est - R_ABC) < 1e-6 && o.err === ''],
  ['common horizon (control)', 'study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.k === 3 && Math.abs(o.est - R_ABC) < 1e-6 && o.err === ''],
  ['HTML in a study name is escaped', 'study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\n<b>x</b>,2.1,0.6,', o => o.k === null && o.err.includes('<b>x</b> has no time horizon')],
];

async function run(page, csv) {
  await page.goto(URL0);   // fresh page: after Run the page switches to the forest tab and hides the CSV box
  await page.fill('#csv-area', csv);
  await page.click('#importCsvBtn');
  await page.click('#runAnalysis');
  return page.evaluate(() => ({ err: document.getElementById('dataErrors').textContent,
    k: lastResults ? lastResults.k : null, est: lastResults ? lastResults.est : null }));
}

(async () => {
  let bad = 0;
  for (const [name, bt, opts] of [
    ['chrome', chromium, { executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe' }],
    ['firefox', firefox, {}], ['webkit', webkit, {}]]) {
    if (process.env.ENGINES && !process.env.ENGINES.split(',').includes(name)) continue;
    const browser = await bt.launch({ headless: true, timeout: 900000, ...opts });
    const res = { engine: name, version: browser.version(), checks: 0, pass: 0, fails: [] };
    const page = await browser.newPage();
    page.setDefaultTimeout(900000); page.setDefaultNavigationTimeout(900000);
    const errs = []; page.on('pageerror', e => errs.push(e.message));
    for (const [label, csv, want] of CASES) {
      const o = await run(page, csv);
      res.checks++; if (want(o)) res.pass++; else res.fails.push(label + ': ' + JSON.stringify(o));
    }
    // refused rerun on the SAME page: valid run, then blank C's tau* and run again -> previous results must be cleared
    for (const [label, tau, msg] of [['rerun, C blank', '', /no time horizon/], ['rerun, C at 24', '24', /different time horizons/]]) {
      await page.goto(URL0);
      await page.fill('#csv-area', 'study,diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12');
      await page.click('#importCsvBtn');
      await page.click('#runAnalysis');
      const st = await page.evaluate(([t]) => {
        const shown = id => getComputedStyle(document.getElementById(id)).display !== 'none';
        const snap = () => ({ res: lastResults !== null, svg: document.querySelectorAll('#forestContainer svg, #funnelContainer svg').length,
          analysis: shown('analysisContent'), report: shown('reportContent'), exp: shown('forestExportBtns') || shown('funnelExportBtns'),
          empties: shown('forestEmpty') && shown('analysisEmpty') && shown('reportEmpty'), table: document.getElementById('resultsTableWrap').textContent.length,
          err: document.getElementById('dataErrors').textContent });
        const before = snap();
        const rows = Array.from(document.querySelectorAll('.study-row')).filter(r => r.querySelector('[data-field="tau"]'));
        rows[2].querySelector('[data-field="tau"]').value = t;
        document.getElementById('runAnalysis').click();
        return { before, after: snap() };
      }, [tau]);
      const b = st.before, a = st.after;
      const okRun = b.res && b.svg === 2 && b.analysis && b.report && b.exp;
      const cleared = !a.res && a.svg === 0 && !a.analysis && !a.report && !a.exp && a.empties && a.table === 0 && msg.test(a.err);
      res.checks++; if (okRun && cleared) res.pass++; else res.fails.push(label + ': ' + JSON.stringify(st));
    }
    res.checks++; if (errs.length === 0) res.pass++; else res.fails.push('page errors: ' + errs.join('; '));
    await browser.close();
    if (res.fails.length) bad++;
    console.log(JSON.stringify(res));
  }
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
