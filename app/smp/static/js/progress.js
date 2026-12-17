// Kurva-S interaktif: hover/fokus menampilkan rincian, klik menyorot periode.
// Ganti granularitas/area memakai jalur fetch lalu menukar bagian laporan saja.
// Tanpa JavaScript, tautan dan formulir tetap bekerja seperti biasa.
(() => {
  const getRoot = () => document.getElementById('view-progress');
  if (!getRoot()) return;

  // Disambungkan ulang setiap kali bagian laporan ditukar.
  function initProgress() {
    const svg = document.getElementById('progressCurve');
    const table = document.getElementById('matrixTable');
    const tip = document.getElementById('progressTip');
    const status = document.getElementById('scStatus');
    if (!svg || !table || !tip) return;

    const dots = [...svg.querySelectorAll('.sc-dot')];
    const bands = [...svg.querySelectorAll('.sc-hover-band')];
    const guide = svg.querySelector('.sc-guide');
    const selectGuide = svg.querySelector('.sc-select-guide');
    const rows = new Map(
      [...table.querySelectorAll('tbody tr[data-key]')].map((row) => [row.dataset.key, row]),
    );
    const wrap = table.closest('.progress-table-wrap');

    function select(key, showRow = false) {
      if (!key) return;
      dots.forEach((dot) => {
        const active = dot.dataset.key === key;
        const base = Number(dot.dataset.baseR);
        dot.setAttribute('r', active ? Math.max(6.5, base) : base);
        dot.classList.toggle('is-selected', active);
      });
      rows.forEach((row, rowKey) => row.classList.toggle('selected', rowKey === key));
      const band = bands.find((item) => item.dataset.key === key);
      if (band) {
        status.textContent = `${band.dataset.label} dipilih, kumulatif ${band.dataset.cum} persen.`;
      }
      const dot = dots.find((item) => item.dataset.key === key);
      if (selectGuide && dot) {
        const x = dot.getAttribute('cx');
        selectGuide.setAttribute('x1', x);
        selectGuide.setAttribute('x2', x);
        selectGuide.setAttribute('opacity', '0.5');
      }
      const row = rows.get(key);
      if (row && wrap && showRow) {
        const rowRect = row.getBoundingClientRect();
        const wrapRect = wrap.getBoundingClientRect();
        const header = table.tHead;
        const headerHeight = header && getComputedStyle(header).position === 'sticky'
          ? header.getBoundingClientRect().height : 0;
        const visibleTop = wrapRect.top + headerHeight;
        if (rowRect.top < visibleTop || rowRect.bottom > wrapRect.bottom) {
          wrap.scrollTop += rowRect.top - visibleTop - 8;
        }
        wrap.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      }
    }

    function positionTip(event, band) {
      const rect = band.getBoundingClientRect();
      const left = event ? event.clientX + 14 : rect.left + rect.width / 2;
      const top = event ? event.clientY - tip.offsetHeight - 14 : rect.top - tip.offsetHeight - 8;
      tip.style.left = `${Math.max(8, Math.min(left, window.innerWidth - tip.offsetWidth - 8))}px`;
      tip.style.top = `${Math.max(8, top)}px`;
    }

    function showTip(event, band) {
      tip.replaceChildren();
      const title = document.createElement('strong');
      title.textContent = band.dataset.label;
      tip.append(title, document.createTextNode(`Kumulatif: ${band.dataset.cum}%`));
      if (band.dataset.key) {
        const extra = document.createElement('span');
        extra.append(
          document.createElement('br'),
          document.createTextNode(`+Bobot: ${band.dataset.added}%`),
          document.createElement('br'),
          document.createTextNode(`+Durasi: ${band.dataset.days} hari kerja`),
        );
        tip.append(extra);
      }
      tip.hidden = false;
      positionTip(event, band);
      tip.classList.add('on');
      const dot = dots[Number(band.dataset.idx)];
      if (guide && dot) {
        guide.setAttribute('x1', dot.getAttribute('cx'));
        guide.setAttribute('x2', dot.getAttribute('cx'));
        guide.setAttribute('opacity', '0.6');
      }
    }

    function hideTip() {
      tip.classList.remove('on');
      if (guide) guide.setAttribute('opacity', '0');
    }

    bands.forEach((band) => {
      band.addEventListener('mouseenter', (event) => showTip(event, band));
      band.addEventListener('mousemove', (event) => positionTip(event, band));
      band.addEventListener('mouseleave', hideTip);
      band.addEventListener('focus', () => showTip(null, band));
      band.addEventListener('blur', hideTip);
      band.addEventListener('click', () => select(band.dataset.key, true));
      band.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          select(band.dataset.key, true);
          rows.get(band.dataset.key)?.querySelector('.matrix-period button')?.focus({ preventScroll: true });
        }
      });
    });

    rows.forEach((row, key) => {
      const button = row.querySelector('.matrix-period button');
      if (!button) return;
      row.querySelector('.matrix-period-label').hidden = true;
      button.hidden = false;
      row.classList.add('matrix-period-selectable');
      row.addEventListener('click', () => select(key));

      const panel = document.getElementById(`progress-plan-${key}`);
      if (panel) {
        panel.hidden = true;
        button.addEventListener('click', () => {
          panel.hidden = !panel.hidden;
          button.setAttribute('aria-expanded', String(!panel.hidden));
        });
      }
    });
  }

  // --- Ganti periode/area tanpa reload --------------------------------------
  initProgress();
  viewSwapper('view-progress', {
    onSwap: initProgress,
    message: (link) =>
      link.classList.contains('gran-btn') ? `Periode rencana: ${link.textContent.trim()}.` : '',
  });
})();