// B5 page harness in a real browser: open rmst-meta.html (file:// URL), paste a CSV, click Import CSV and Run, and print
// {rows, meta, dataErrors, csvWarn} as JSON.   node b5_page_chrome.cjs <rmst-meta.html> <csv-file>
// playwright-core is resolved from B5_PLAYWRIGHT_CORE (or NODE_PATH); the browser from CHROME_PATH or B5_CHROME
// (default: the Windows system Chrome path, so on Linux CI set CHROME_PATH or the tests skip).
// The pytest wrappers skip when either is unavailable.
'use strict';
const fs = require('fs'), path = require('path'), { pathToFileURL } = require('url');
const [pageFile, csvFile] = process.argv.slice(2);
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
  const csvWarn = await page.evaluate(() => { const w = document.getElementById('csvWarn'); return w ? w.textContent : ''; });
  await page.click('#runAnalysis');
  const out = await page.evaluate(() => ({
    mode: document.getElementById('inputMode').value,
    meta: lastResults ? { k: lastResults.k, est: lastResults.est, names: lastResults.studies.map(s => s.name),
      diffs: lastResults.studies.map(s => s.diff), ses: lastResults.studies.map(s => s.seDiff), taus: lastResults.studies.map(s => s.tau) } : null,
    dataErrors: document.getElementById('dataErrors').textContent }));
  await browser.close();
  console.log(JSON.stringify({ ...out, csvWarn, pageErrors: errs }));
})().catch(e => { console.error(e); process.exit(2); });
