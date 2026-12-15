const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

test('respons terlambat tidak menimpa pilihan terakhir', async () => {
  const listeners = {};
  const pending = [];
  const rendered = [];
  class Element {
    constructor(href) { this.href = href; }
    closest() { return this; }
    getAttribute() { return this.href; }
  }
  let root = { contains: () => true, replaceWith: next => { root = next; rendered.push(next.id); } };
  const document = {
    getElementById: () => root,
    createElement: () => ({ setAttribute() {} }),
    body: { append() {} },
    addEventListener: (name, fn) => { listeners[name] = fn; },
  };
  class DOMParser {
    parseFromString(html) {
      return { getElementById: () => ({ id: html, contains: () => true, replaceWith: next => { root = next; rendered.push(next.id); }, querySelectorAll: () => [] }) };
    }
  }
  const location = { origin: 'http://localhost', pathname: '/productivity', href: 'http://localhost/productivity', hash: '', assign: url => rendered.push(`redirect ${url}`) };
  const window = { location, scrollY: 0, scrollTo() {}, addEventListener() {} };
  const context = {
    document, window, DOMParser, Element, URL,
    history: { pushState: (_a, _b, path) => { location.href = `http://localhost${path}`; } },
    fetch: url => new Promise((resolve, reject) => pending.push({ url, resolve, reject })),
  };
  vm.runInNewContext(readFileSync(join(__dirname, '../smp/static/js/swapper.js'), 'utf8'), context);
  window.viewSwapper('view-productivity');
  const click = href => listeners.click({ target: new Element(href), button: 0, preventDefault() {} });
  click('http://localhost/productivity?period=1');
  click('http://localhost/productivity?period=2');
  pending[1].resolve({ ok: true, text: async () => 'period-2' });
  await new Promise(setImmediate);
  pending[0].resolve({ ok: true, text: async () => 'period-1' });
  await new Promise(setImmediate);
  assert.deepEqual(rendered, ['period-2']);
  assert.equal(location.href, 'http://localhost/productivity?period=2');
});
