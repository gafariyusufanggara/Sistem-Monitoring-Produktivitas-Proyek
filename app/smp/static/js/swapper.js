// Tukar isi bagian halaman tanpa reload: klik tautan dan submit formulir GET
// di dalam elemen akar ditukar dengan HTML halaman yang sama, lalu halaman
// memasang ulang interaksinya lewat onSwap. Tanpa JavaScript, tautan dan
// formulir tetap bekerja seperti biasa.
window.viewSwapper = (rootId, { beforeSwap, onSwap, message } = {}) => {
  const root = () => document.getElementById(rootId);
  if (!root()) return;

  const parser = new DOMParser();
  const live = document.createElement('p');
  live.className = 'sr-only';
  live.setAttribute('role', 'status');
  live.setAttribute('aria-live', 'polite');
  document.body.append(live);

  const swap = (html, { link, focusId, text } = {}) => {
    const next = parser.parseFromString(html, 'text/html').getElementById(rootId);
    if (!next) return false;
    const state = beforeSwap?.();
    const top = window.scrollY;
    root().replaceWith(next);
    window.scrollTo(0, top);
    onSwap?.(next, state, { link, focusId });
    if (link) {
      const href = link.getAttribute('href');
      [...next.querySelectorAll('a[href]')]
        .find((item) => item.getAttribute('href') === href)
        ?.focus({ preventScroll: true });
    } else if (focusId) {
      next.querySelector(`#${focusId}`)?.focus({ preventScroll: true });
    }
    // Tautan periode memakai fragmen (#...) untuk menunjuk panel rinciannya.
    if (window.location.hash) {
      document.getElementById(window.location.hash.slice(1))?.scrollIntoView({ block: 'nearest' });
    }
    if (text) live.textContent = text;
    return true;
  };

  let latestLoad = 0;
  const load = async (url, options) => {
    const request = ++latestLoad;
    try {
      const res = await fetch(url, { headers: { 'X-Requested-With': 'fetch' } });
      const html = res.ok ? await res.text() : '';
      if (request !== latestLoad) return;
      if (!res.ok || !swap(html, options)) window.location.assign(url);
    } catch {
      if (request === latestLoad) window.location.assign(url);
    }
  };

  const samePage = (url) =>
    url.origin === window.location.origin && url.pathname === window.location.pathname;

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target instanceof Element ? event.target.closest('a[href]') : null;
    if (!link || !root()?.contains(link)) return;
    const url = new URL(link.href, window.location.href);
    if (!samePage(url)) return;
    event.preventDefault();
    if (url.href === window.location.href) return;
    history.pushState(null, '', url.pathname + url.search + url.hash);
    load(url.href, { link, text: message?.(link) });
  });

  document.addEventListener('submit', (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || form.method !== 'get') return;
    if (!root()?.contains(form)) return;
    const url = new URL(form.action, window.location.href);
    url.search = new URLSearchParams(new FormData(form)).toString();
    event.preventDefault();
    history.pushState(null, '', url.pathname + url.search);
    load(url.href, { focusId: form.querySelector('select')?.id });
  });

  window.addEventListener('popstate', () => {
    load(window.location.href);
  });
};