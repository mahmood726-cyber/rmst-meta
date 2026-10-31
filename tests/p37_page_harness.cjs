// Paper-37 test harness: run rmst-meta.html's inline script under Node + linkedom, paste a CSV, click Import CSV and Run,
// and print {meta, dataErrors} as JSON.   node p37_page_harness.cjs <rmst-meta.html> <csv-file>
// linkedom is resolved from NODE_PATH; the pytest wrapper skips when it is not available.
'use strict';
const fs = require('fs'), vm = require('vm');
const { parseHTML } = require('linkedom');
const [pageFile, csvFile] = process.argv.slice(2);
const { window, document } = parseHTML(fs.readFileSync(pageFile, 'utf8'));
const SelProto = Object.getPrototypeOf(document.createElement('select'));
Object.defineProperty(SelProto, 'value', { configurable: true,
  get() { const o = this.querySelector('option[selected]') || this.querySelector('option'); return o ? o.getAttribute('value') : ''; },
  set(v) { for (const o of this.querySelectorAll('option')) { if (o.getAttribute('value') === String(v)) o.setAttribute('selected', ''); else o.removeAttribute('selected'); } } });
const InProto = Object.getPrototypeOf(document.createElement('input'));
const VALID_FLOAT = /^-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$/; // HTML <input type=number> value sanitisation
Object.defineProperty(InProto, 'value', { configurable: true,
  get() { const v = this.hasAttribute('data-live') ? this.getAttribute('data-live') : (this.getAttribute('value') || ''); return this.getAttribute('type') === 'number' ? (VALID_FLOAT.test(v.trim()) ? v.trim() : '') : v; },
  set(v) { this.setAttribute('data-live', String(v)); } });
window.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
window.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
window.window = window; window.self = window;
for (const k of ['setTimeout', 'clearTimeout', 'Math', 'JSON', 'Number', 'String', 'Array', 'Object', 'isFinite', 'parseFloat', 'parseInt', 'isNaN', 'Error', 'TypeError', 'RangeError', 'Date', 'RegExp', 'Promise']) window[k] = globalThis[k];
window.Blob = class {}; window.URL = { createObjectURL: () => 'blob:x', revokeObjectURL() {} };
window.XMLSerializer = class { serializeToString(el) { return el.outerHTML; } };
const ctx = vm.createContext(window);
const saved = { warn: console.warn, log: console.log }; console.warn = () => {}; console.log = () => {};
for (const s of document.querySelectorAll('script')) if (!s.getAttribute('src')) vm.runInContext(s.textContent, ctx);
const click = el => el.dispatchEvent(new window.Event('click', { bubbles: true }));
document.getElementById('csv-area').value = fs.readFileSync(csvFile, 'utf8');
click(document.getElementById('importCsvBtn'));
click(document.getElementById('runAnalysis'));
const meta = vm.runInContext('lastResults', ctx);
Object.assign(console, saved);
console.log(JSON.stringify({ meta: meta ? { k: meta.k, est: meta.est, names: meta.studies.map(s => s.name) } : null,
  dataErrors: document.getElementById('dataErrors').textContent }));
