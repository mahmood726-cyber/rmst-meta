// B5 rerun harness in a real browser: open rmst-meta.html (file:// URL), import <csv1> and Run, then WITHOUT reloading
// set the tau* field of study <rowIndex> to <newTau> and Run again; print what the result panels show afterwards.
//   node b5_rerun_chrome.cjs <rmst-meta.html> <csv-file> <rowIndex> <newTau>
// playwright-core from B5_PLAYWRIGHT_CORE (or NODE_PATH); browser from CHROME_PATH or B5_CHROME (default: Windows Chrome).
'use strict';
const fs = require('fs'), path = require('path'), { pathToFileURL } = require('url');
const [pageFile, csvFile, rowIndex, newTau] = process.argv.slice(2);
const { chromium } = require(process.env.B5_PLAYWRIGHT_CORE || 'playwright-core');
(async () => {
  const browser = await chromium.launch({ headless: true, timeout: 900000,
    executablePath: process.env.CHROME_PATH || process.env.B5_CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe' });
  const page = await browser.newPage();
  page.setDefaultTimeout(900000); page.setDefaultNavigationTimeout(900000);
  const errs = []; page.on('pageerror', e => errs.push(e.message));
  await page.goto(pathToFileURL(path.resolve(pageFile)).href);
  await page.fill('#csv-area', fs.readFileSync(csvFile, 'utf8'));
  await page.click('#importCsvBtn');
  await page.click('#runAnalysis');
  const state = () => page.evaluate(() => {
    const shown = id => { const e = document.getElementById(id); return !!e && getComputedStyle(e).display !== 'none'; };
    return { hasResults: lastResults !== null, forestSvg: document.querySelectorAll('#forestContainer svg').length,
      funnelSvg: document.querySelectorAll('#funnelContainer svg').length, forestEmpty: shown('forestEmpty'),
      analysisContent: shown('analysisContent'), analysisEmpty: shown('analysisEmpty'), reportContent: shown('reportContent'),
      reportEmpty: shown('reportEmpty'), forestExport: shown('forestExportBtns'), funnelExport: shown('funnelExportBtns'),
      reportText: document.getElementById('resultsTableWrap').textContent.length, dataErrors: document.getElementById('dataErrors').textContent };
  });
  const first = await state();
  await page.evaluate(([i, t]) => {
    const rows = Array.from(document.querySelectorAll('.study-row')).filter(r => r.querySelector('[data-field="tau"]'));
    rows[Number(i)].querySelector('[data-field="tau"]').value = t;
    document.getElementById('runAnalysis').click();   // same page, no reload; the button sits on the hidden Data tab
  }, [rowIndex, newTau]);
  const second = await state();
  await browser.close();
  console.log(JSON.stringify({ first, second, pageErrors: errs }));
})().catch(e => { console.error(e); process.exit(2); });
