// Ganti filter rencana (area, tab periode, dan pilihan periode) tanpa reload
// halaman: ambil ulang HTML yang sama, lalu tukar bagian laporan saja.
// Tanpa JavaScript, tautan dan tombol tetap bekerja seperti biasa.
(() => {
  const getRoot = () => document.getElementById('view-productivity');
  let chartSelection = null;
  let navigationVersion = 0;

  function showSelection(root, keyboard) {
    const wrap = root.querySelector('.report-table-wrap');
    const row = root.querySelector('#manpowerTable tr.mp-selected');
    const header = root.querySelector('#manpowerTable thead');
    if (wrap && row) {
      const headerHeight = header && getComputedStyle(header).position === 'sticky'
        ? header.getBoundingClientRect().height : 0;
      const top = wrap.getBoundingClientRect().top + headerHeight;
      wrap.scrollTop += row.getBoundingClientRect().top - top - 8;
    }
    const detail = root.querySelector('#manpowerDetail');
    detail?.scrollIntoView({ block: 'start', inline: 'nearest' });
    if (keyboard) detail?.querySelector('#manpowerDetailTitle')?.focus({ preventScroll: true });
  }

  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const root = getRoot();
    const target = event.target;
    if (root?.contains(target) && target.closest?.('a[href]')) navigationVersion++;
    const link = target.closest?.('.mp-column');
    if (!link || !root?.contains(link)) {
      if (root?.contains(target) && target.closest?.('a[href]')) chartSelection = null;
      return;
    }
    const keyboard = event.detail === 0;
    chartSelection = { href: link.href, keyboard };
    if (link.href === window.location.href && link.getAttribute('aria-current') === 'true') {
      event.preventDefault();
      showSelection(root, keyboard);
    }
  }, true);

  document.addEventListener('submit', (event) => {
    if (getRoot()?.contains(event.target)) {
      chartSelection = null;
      navigationVersion++;
    }
  }, true);
  window.addEventListener('popstate', () => { chartSelection = null; navigationVersion++; });

  viewSwapper('view-productivity', {
    // Pertahankan posisi gulir horizontal grafik personel.
    beforeSwap: () => getRoot()?.querySelector('.mp-scroll')?.scrollLeft ?? 0,
    onSwap: (next, left, { link } = {}) => {
      const box = next.querySelector('.mp-scroll');
      if (box) box.scrollLeft = left;
      const selection = chartSelection;
      chartSelection = null;
      if (selection && (link?.href ?? window.location.href) === selection.href && selection.href === next.querySelector('.mp-column[aria-current="true"]')?.href) {
        const version = navigationVersion;
        requestAnimationFrame(() => {
          if (getRoot() === next && navigationVersion === version) showSelection(next, selection.keyboard);
        });
      }
    },
    message: (link) =>
      link.classList.contains('gran-btn') ? `Periode rencana: ${link.textContent.trim()}.` : '',
  });
})();