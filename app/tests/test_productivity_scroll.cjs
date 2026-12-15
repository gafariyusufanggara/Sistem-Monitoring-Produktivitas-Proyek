const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

function setup({ hash = '', headerPosition = 'sticky', deferFrames = false } = {}) {
  const listeners = {};
  const calls = [];
  const frames = [];
  const heading = { focus: options => calls.push(['focus', options]) };
  const detail = {
    scrollIntoView: options => calls.push(['detail', options]),
    querySelector: () => heading,
  };
  const header = { getBoundingClientRect: () => ({ height: 60 }) };
  const row = { getBoundingClientRect: () => ({ top: 900, bottom: 1000 }) };
  const wrap = { scrollTop: 0, getBoundingClientRect: () => ({ top: 100, bottom: 500 }) };
  const chart = { scrollLeft: 75 };
  const root = {
    contains: () => true,
    querySelector: selector => ({
      '.mp-scroll': chart, '.report-table-wrap': wrap,
      '#manpowerTable tr.mp-selected': row, '#manpowerTable thead': header,
      '#manpowerDetail': detail,
    '.mp-column[aria-current="true"]': { href: 'http://localhost/productivity?period=1#manpowerDetail' },
    })[selector],
  };
  let options;
  const location = { hash, href: `http://localhost/productivity${hash}` };
  const context = {
    document: { getElementById: () => root, addEventListener: (name, fn) => { listeners[name] = fn; } },
    window: { location, addEventListener: (name, fn) => { listeners[name] = fn; } },
    getComputedStyle: () => ({ position: headerPosition }),
    requestAnimationFrame: fn => deferFrames ? frames.push(fn) : fn(),
    viewSwapper: (_id, config) => { options = config; },
  };
  vm.runInNewContext(readFileSync(join(__dirname, '../smp/static/js/productivity.js'), 'utf8'), context);
  return { options, root, chart, wrap, calls, listeners, location, frames };
}

test('pilih batang menggulir baris di bawah header dan menuju rincian', () => {
  const { options, root, wrap, calls, location, listeners } = setup();
  assert.equal(wrap.scrollTop, 0);
  const link = {
    href: 'http://localhost/productivity?period=1#manpowerDetail',
    classList: { contains: () => true },
  };
  listeners.click({ button: 0, detail: 0, target: { closest: () => link } });
  location.hash = '#manpowerDetail';
  options.onSwap(root, 75, { link });
  assert.equal(wrap.scrollTop, 732);
  assert.equal(calls[0][0], 'detail');
  assert.equal(calls[0][1].block, 'start');
  assert.equal(calls[1][0], 'focus');
  assert.equal(calls[1][1].preventScroll, true);
});

test('klik mouse pada layar kecil menggulir tanpa memindahkan fokus', () => {
  const { options, root, wrap, calls, listeners } = setup({ headerPosition: 'absolute' });
  const link = {
    href: 'http://localhost/productivity?period=1#manpowerDetail',
    classList: { contains: () => true },
  };
  listeners.click({ button: 0, detail: 1, target: { closest: () => link } });
  options.onSwap(root, 20, { link });
  assert.equal(wrap.scrollTop, 792);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], 'detail');
});

test('filter dan riwayat tidak menggulir rincian atau tabel', () => {
  const { options, root, wrap, calls, location } = setup({ headerPosition: 'absolute' });
  options.onSwap(root, 20, {});
  assert.equal(wrap.scrollTop, 0);
  assert.equal(calls.length, 0);
  location.hash = '#manpowerDetail';
  options.onSwap(root, 20, {});
  assert.equal(wrap.scrollTop, 0);
  assert.equal(calls.length, 0);
});

test('klik batang saat respons baris tertunda mengikuti pilihan setelah swap', () => {
  const { options, root, wrap, calls, listeners, location } = setup();
  const link = {
    href: 'http://localhost/productivity?period=1#manpowerDetail',
    getAttribute: () => null,
  };
  location.href = link.href;
  listeners.click({ button: 0, detail: 1, target: { closest: () => link }, preventDefault() {} });
  assert.equal(wrap.scrollTop, 0);
  options.onSwap(root, 75, { link });
  assert.equal(wrap.scrollTop, 732);
  assert.equal(calls[0][0], 'detail');
});

test('tabel kosong serta filter tidak memicu niat klik lama', () => {
  const { options, root, wrap, calls, listeners } = setup();
  options.onSwap(root, 0, {});
  const link = { href: 'http://localhost/productivity?period=1#manpowerDetail' };
  listeners.click({ button: 0, detail: 1, target: { closest: () => link } });
  listeners.submit({ target: {} });
  options.onSwap(root, 0, { link });
  assert.equal(wrap.scrollTop, 0);
  assert.equal(calls.length, 0);
});

test('batang lama diklik ulang saat respons tertunda tetap dipulihkan', () => {
  const { options, root, wrap, calls, listeners, location } = setup();
  const link = {
    href: 'http://localhost/productivity?period=1#manpowerDetail',
    getAttribute: () => 'true',
  };
  location.href = link.href;
  listeners.click({ button: 0, detail: 0, target: { closest: () => link }, preventDefault() {} });
  assert.equal(wrap.scrollTop, 732);
  wrap.scrollTop = 0;
  options.onSwap(root, 0, { link });
  assert.equal(wrap.scrollTop, 732);
  assert.equal(calls.filter(call => call[0] === 'focus').length, 2);
});

test('pilihan ulang setelah Back tetap dipulihkan saat respons tiba', () => {
  const { options, root, wrap, calls, listeners, location } = setup();
  const link = {
    href: 'http://localhost/productivity?period=1#manpowerDetail',
    getAttribute: () => 'true',
  };
  location.href = link.href;
  listeners.popstate();
  listeners.click({ button: 0, detail: 0, target: { closest: () => link }, preventDefault() {} });
  wrap.scrollTop = 0;
  options.onSwap(root, 0, {});
  assert.equal(wrap.scrollTop, 732);
  assert.equal(calls.filter(call => call[0] === 'focus').length, 2);
});

test('filter membatalkan gulir dari frame yang belum dijalankan', () => {
  const { options, root, wrap, calls, listeners, frames } = setup({ deferFrames: true });
  const link = { href: 'http://localhost/productivity?period=1#manpowerDetail' };
  listeners.click({ button: 0, detail: 0, target: { closest: () => link } });
  options.onSwap(root, 0, { link });
  assert.equal(frames.length, 1);
  listeners.submit({ target: {} });
  frames[0]();
  assert.equal(wrap.scrollTop, 0);
  assert.equal(calls.length, 0);
});

test('batang yang telah dipilih tetap membawa ke rincian saat diklik ulang', () => {
  const { listeners, calls, location } = setup({ hash: '#manpowerDetail' });
  const link = { href: location.href, getAttribute: () => 'true' };
  let prevented = false;
  listeners.click({ button: 0, detail: 0, target: { closest: () => link }, preventDefault: () => { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(calls[0][0], 'detail');
  assert.equal(calls[1][0], 'focus');
});
