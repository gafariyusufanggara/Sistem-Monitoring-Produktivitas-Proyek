const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

function setup(headerPosition = 'sticky', hasDetails = true) {
  const handlers = {};
  const calls = [];
  const buttonHandlers = {};
  const rowHandlers = {};
  const label = { hidden: false };
  const selection = [];
  const panel = { hidden: false };
  const attrs = {};
  const button = {
    hidden: true,
    focus: (options) => calls.push(options),
    addEventListener: (name, handler) => { buttonHandlers[name] = handler; },
    setAttribute: (name, value) => { attrs[name] = value; },
  };
  const row = {
    dataset: { key: 'period' },
    classList: { add() {}, toggle: (...args) => selection.push(args) },
    getBoundingClientRect: () => ({ top: 700, bottom: 800 }),
    querySelector: (selector) => ({
      '.matrix-period-label': label,
      '.matrix-period button': button,
    })[selector],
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
    progressTip: {}, scStatus: {}, 'progress-plan-period': hasDetails ? panel : null,
  };
  const context = {
    document: { getElementById: (id) => elements[id] },
    getComputedStyle: () => ({ position: headerPosition }),
    viewSwapper() {},
  };
  vm.runInNewContext(readFileSync(join(__dirname, '../smp/static/js/progress.js'), 'utf8'), context);
  function clickDate() {
    buttonHandlers.click?.();
    rowHandlers.click(); // Click on the date button bubbles to the summary row.
  }
  return { handlers, wrap, calls, panel, button, rowHandlers, clickDate, attrs, label, selection };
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
  const { handlers, clickDate, wrap, calls } = setup('absolute');
  let prevented = false;
  handlers.keydown({ key: 'Enter', preventDefault: () => { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(wrap.scrollTop, 592);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].preventScroll, true);
  clickDate();
  assert.equal(wrap.scrollTop, 592);
  assert.equal(calls.length, 2);
});

test('klik baris menyorot periode; tombol tanggal juga buka-tutup rincian', () => {
  const { panel, button, rowHandlers, clickDate, attrs, label, selection } = setup();
  assert.equal(panel.hidden, true);
  assert.equal(label.hidden, true);
  assert.equal(button.hidden, false);
  rowHandlers.click();
  assert.equal(panel.hidden, true);
  assert.deepEqual(selection.pop(), ['selected', true]);
  clickDate();
  assert.equal(panel.hidden, false);
  assert.equal(attrs['aria-expanded'], 'true');
  assert.deepEqual(selection.pop(), ['selected', true]);
  clickDate();
  assert.equal(panel.hidden, true);
  assert.equal(attrs['aria-expanded'], 'false');
});

test('tanggal tanpa rincian tetap menyorot periode lewat tombol tanggal', () => {
  const { button, clickDate, attrs, selection } = setup('sticky', false);
  assert.equal(button.hidden, false);
  clickDate();
  assert.deepEqual(selection, [['selected', true]]);
  assert.equal(attrs['aria-expanded'], undefined);
});
