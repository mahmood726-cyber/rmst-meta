'use strict';
// Three-engine check (Chrome, Firefox, WebKit) of the B5 CSV column-count fix in rmst-meta.html, through the page's own
// CSV import and Run buttons.   node tests/engines_b5_csv.cjs <baseUrl> [playwright-core path]
// Needs a static server for the repository root; Firefox and WebKit from PLAYWRIGHT_BROWSERS_PATH.
// Reference: R 4.6.0 / metafor 5.2.1 REML on rows B (0.8, 0.5) and C (2.1, 0.6): 1.4076923076923076.
const [base, pwPath] = process.argv.slice(2);
const { chromium, firefox, webkit } = require(pwPath || 'playwright-core');
const URL0 = base.replace(/\/+$/, '') + '/rmst-meta.html';
const R_BC = 1.4076923076923076;
// metafor 5.2.1 REML (threshold 1e-12) on (11.2 - 9.4, sqrt(0.61)), (12.3 - 9.6, sqrt(0.41)): tau2 = 0
const R_TWOARM = 2.3382352941176467;
// metafor 5.2.1 REML (threshold 1e-12) on (1.2, 0.4), (0.8, 0.5), (2.1, 0.6)
const R_ABC = 1.2810038031105095;
// metafor 5.2.1 REML (threshold 1e-12) on (12.3 - 9.6, sqrt(0.41)), (13.4 - 10.1, sqrt(0.85)): tau2 = 0
const R_TWOARM_BC = 2.8952380952380952;
const CASES = [
  ['no tau column, decimal comma in A', 'study,diff,se\nA,1,2,0.4\nB,0.8,0.5\nC,2.1,0.6', o => o.mode === 'diff' && o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && /A \(4 columns\)/.test(o.warn)],
  ['decimal comma in first data row', 'study,diff,se,tau\nA,1,2,0,4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.mode === 'diff' && o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && /A \(6 columns\)/.test(o.warn)],
  ['headerless rows that disagree: refused', 'A,1,2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.names === null && /no header row/.test(o.warn) && /\(4, 5\)/.test(o.warn)],
  ['headerless malformed majority: refused', 'A,1,2,0.4,12\nB,0,8,0.5,12\nC,2.1,0.6,12', o => o.names === null && /no header row/.test(o.warn)],
  ['headerless two-arm, blank tau: stays two-arm', 'A,11.2,0.6,9.4,0.5,\nB,12.3,0.5,9.6,0.4,', o => o.mode === 'twoarm' && o.names === 'A,B' && Math.abs(o.est - R_TWOARM) < 1e-9 && o.warn === ''],
  ['header with an empty last name: six columns, two-arm', 'study,r1,se1,r2,se2,\nA,11.2,0.6,9.4,0.5,\nB,12.3,0.5,9.6,0.4,', o => o.mode === 'twoarm' && o.names === 'A,B' && Math.abs(o.est - R_TWOARM) < 1e-9 && o.warn === ''],
  ['headerless TSV, blank tau: last trailing tab kept', 'A\t11.2\t0.6\t9.4\t0.5\t\nB\t12.3\t0.5\t9.6\t0.4\t', o => o.mode === 'twoarm' && o.names === 'A,B' && Math.abs(o.est - R_TWOARM) < 1e-9 && o.warn === ''],
  ['declared extra column, empty last field (control)', 'study,diff,se,tau,note\nA,1.2,0.4,12,x\nB,0.8,0.5,12,\nC,2.1,0.6,12,z', o => o.names === 'A,B,C' && o.warn === ''],
  ['trailing separator beyond the header: not imported', 'study,diff,se,tau,note\nA,1.2,0.4,12,x\nB,0.8,0.5,12,\nC,2.1,0.6,12,z,', o => o.names === 'A,B' && /C \(6 columns\)/.test(o.warn)],
  ['decimal comma + trailing empty field: not imported', 'study,diff,se,tau\nA,1,2,0.4,\nB,0.8,0.5,\nC,2.1,0.6,', o => o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && /A \(5 columns\)/.test(o.warn)],
  ['TSV decimal comma + trailing empty field: not imported', 'study\tdiff\tse\ttau\nA\t1,2\t0.4\t\nB\t0.8\t0.5\t\nC\t2.1\t0.6\t', o => o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && o.warn.includes("A (not a number: '1,2')")],
  ['TSV decimal comma, tau omitted: not split', 'study\tdiff\tse\ttau\nA\t1,2\t0.4\nB\t0.8\t0.5\nC\t2.1\t0.6', o => o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && o.warn.includes("A (not a number: '1,2')")],
  ['CSV malformed number: row named', 'study,diff,se,tau\nA,1.2abc,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.names === 'B,C' && o.warn.includes("A (not a number: '1.2abc')")],
  ['plain TSV, tau omitted (control)', 'study\tdiff\tse\ttau\nA\t1.2\t0.4\nB\t0.8\t0.5\nC\t2.1\t0.6', o => o.names === 'A,B,C' && Math.abs(o.est - R_ABC) < 1e-9 && o.warn === ''],
  ['semicolon file: no numbers read', 'study;diff;se;tau\nA;1,2;0,4;12\nB;0,8;0,5;12\nC;2,1;0,6;12', o => o.names === null],
  ['fewer fields than the header (tau omitted): imported', 'study,diff,se,tau\nA,1.2,0.4\nB,0.8,0.5\nC,2.1,0.6', o => o.names === 'A,B,C' && Math.abs(o.est - R_ABC) < 1e-9 && o.warn === ''],
  ['two-arm file (control)', 'study,r1,se1,r2,se2,tau\nA,11.2,0.6,9.4,0.5,24\nB,12.3,0.5,9.6,0.4,24', o => o.mode === 'twoarm' && o.names === 'A,B' && o.warn === ''],
  // B5 follow-up: a headerless file whose FIRST row has a malformed number is data, and the bad cell is named
  ['headerless first row NA: named', 'A,NA,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.mode === 'diff' && o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && o.warn.includes("A (not a number: 'NA')")],
  ['headerless first row word among numbers: named', 'A,abc,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && o.warn.includes("A (not a number: 'abc')")],
  ['headerless TSV first row NA: named', 'A\tNA\t0.4\t12\nB\t0.8\t0.5\t12\nC\t2.1\t0.6\t12', o => o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && o.warn.includes("A (not a number: 'NA')")],
  ['headerless two-arm first row NA: named', 'A,NA,0.6,9.4,0.5,24\nB,12.3,0.5,9.6,0.4,24\nC,13.4,0.7,10.1,0.6,24', o => o.mode === 'twoarm' && o.names === 'B,C' && Math.abs(o.est - R_TWOARM_BC) < 1e-9 && o.warn.includes("A (not a number: 'NA')")],
  ['genuine header rmst_diff (control)', 'study,rmst_diff,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.mode === 'diff' && o.names === 'A,B,C' && o.warn === ''],
  ['genuine header with units (control)', 'Trial,Difference (months),SE,tau (months)\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.mode === 'diff' && o.names === 'A,B,C' && o.warn === ''],
  // B5: header names decide the columns (any order); unmappable headers are refused with the columns named
  ['header se before rmst_diff: mapped by name', 'study,se,rmst_diff,tau\nA,0.4,1.2,12\nB,0.5,0.8,12\nC,0.6,2.1,12', o => o.mode === 'diff' && o.names === 'A,B,C' && Math.abs(o.est - R_ABC) < 1e-9 && o.warn === ''],
  ['header tau first: mapped by name', 'tau,study,SE_diff,RMST_diff\n12,A,0.4,1.2\n12,B,0.5,0.8\n12,C,0.6,2.1', o => o.mode === 'diff' && o.names === 'A,B,C' && Math.abs(o.est - R_ABC) < 1e-9 && o.warn === ''],
  ['two-arm header control first: sign kept', 'Study,RMST_ctrl,SE_ctrl,RMST_exp,SE_exp,Tau\nA,9.4,0.5,11.2,0.6,24\nB,9.6,0.4,12.3,0.5,24', o => o.mode === 'twoarm' && o.names === 'A,B' && Math.abs(o.est - R_TWOARM) < 1e-9 && o.warn === ''],
  ['two-arm header SEs first: mapped by name', 'study,se1,se2,rmst1,rmst2,tau\nA,0.6,0.5,11.2,9.4,24\nB,0.5,0.4,12.3,9.6,24', o => o.mode === 'twoarm' && o.names === 'A,B' && Math.abs(o.est - R_TWOARM) < 1e-9 && o.warn === ''],
  ['documented two-arm names (control)', 'Study,RMST_exp,SE_exp,RMST_ctrl,SE_ctrl,Tau\nA,11.2,0.6,9.4,0.5,24\nB,12.3,0.5,9.6,0.4,24', o => o.mode === 'twoarm' && o.names === 'A,B' && Math.abs(o.est - R_TWOARM) < 1e-9 && o.warn === ''],
  ['unrecognised header: refused, columns named', 'study,foo,bar,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.names === null && /Nothing imported/.test(o.warn) && o.warn.includes("'foo'") && o.warn.includes("'bar'")],
  ['duplicated role: refused', 'study,se,se,tau\nA,1.2,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.names === null && /Nothing imported/.test(o.warn) && o.warn.includes("'se'")],
  ['partial two-arm header: refused', 'study,rmst1,se1,rmst2,note,tau\nA,11.2,0.6,9.4,0.5,24\nB,12.3,0.5,9.6,0.4,24', o => o.names === null && /Nothing imported/.test(o.warn) && o.warn.includes("'note'")],
  // B5: an empty effect or SE is named, including in a headerless first row (it used to be read as a header)
  ['headerless first row blank second cell: named', 'A,,0.4,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.mode === 'diff' && o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && o.warn.includes('A (empty: RMST difference)')],
  ['headerless two-arm first row blank second cell: named', 'A,,0.6,9.4,0.5,24\nB,11.2,0.6,9.4,0.5,24\nC,12.3,0.5,9.6,0.4,24', o => o.mode === 'twoarm' && o.names === 'B,C' && Math.abs(o.est - R_TWOARM) < 1e-9 && o.warn.includes('A (empty: RMST exp)')],
  ['blank SE under a header: named', 'study,diff,se,tau\nA,1.2,,12\nB,0.8,0.5,12\nC,2.1,0.6,12', o => o.names === 'B,C' && Math.abs(o.est - R_BC) < 1e-9 && o.warn.includes('A (empty: SE of the difference)')],
];

async function run(page, csv) {
  await page.goto(URL0);   // fresh page: after Run the page switches to the forest tab and hides the CSV box
  await page.fill('#csv-area', csv);
  await page.click('#importCsvBtn');
  const warn = await page.evaluate(() => document.getElementById('csvWarn').textContent);
  await page.click('#runAnalysis');
  return page.evaluate(w => ({ warn: w, mode: document.getElementById('inputMode').value,
    names: lastResults ? lastResults.studies.map(s => s.name).join(',') : null, est: lastResults ? lastResults.est : null }), warn);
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
    res.checks++; if (errs.length === 0) res.pass++; else res.fails.push('page errors: ' + errs.join('; '));
    await browser.close();
    if (res.fails.length) bad++;
    console.log(JSON.stringify(res));
  }
  process.exit(bad ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
