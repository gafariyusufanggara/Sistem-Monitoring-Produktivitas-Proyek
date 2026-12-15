const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

function setup(headerPosition = 'sticky') {
  const handlers = {};
  const rowHandlers = {};
  const calls = [];
  const row = {
    dataset: { key: 'period' },
    classList: { toggle() {} },
    getBoundingClientRect: () => ({ top: 700, bottom: 800 }),
    querySelector: () => ({ focus: (options) => calls.push(options) }),
    addEventListener: (name, handler) => { rowHandlers[name] = handler; },
  };
  const band = {
    dataset: { key: 'period', label: 'Periode', cum: '10', idx: '0' },
    addEventListener: (name, handler) => { handlers[name] = handler; },
  };
  const wrap = {
    scrollTop: 0,
    getBoundingClientRect: () => ({ top: 100, bottom: 500 }),
    scrollIntoView: (options) => calls.push(options),
  };
  const header = { getBoundingClientRect: () => ({ height: 80 }) };
  const table = {
    tHead: header,
    closest: () => wrap,
    querySelectorAll: () => [row],
  };
  const svg = {
    querySelectorAll: (selector) => selector === '.sc-hover-band' ? [band] : [],
    querySelector: () => null,
  };
  const elements = {
    'view-progress': {}, progressCurve: svg, matrixTable: table,
    progressTip: {}, scStatus: {},
  };
  const context = {
    document: { getElementById: (id) => elements[id] },
    getComputedStyle: () => ({ position: headerPosition }),
    viewSwapper() {},
  };
  vm.runInNewContext(readFileSync(join(__dirname, '../smp/static/js/progress.js'), 'utf8'), context);
  return { handlers, rowHandlers, wrap, calls };
}

test('kurva membawa baris ke bawah header dan ke layar, tanpa menggulir saat inisialisasi', () => {
  const { handlers, wrap, calls } = setup();
  assert.equal(wrap.scrollTop, 0);
  assert.equal(calls.length, 0);
  handlers.click();
  assert.equal(wrap.scrollTop, 512);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].block, 'nearest');
});

test('Enter memilih kurva di layar sempit dan rincian tidak menggulir tabel', () => {
  const { handlers, rowHandlers, wrap, calls } = setup('absolute');
  let prevented = false;
  handlers.keydown({ key: 'Enter', preventDefault: () => { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(wrap.scrollTop, 592);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].preventScroll, true);
  rowHandlers.click({ target: { closest: () => ({}) } });
  assert.equal(wrap.scrollTop, 592);
  assert.equal(calls.length, 2);
});
