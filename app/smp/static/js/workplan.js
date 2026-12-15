// Gantt estafet Rencana Kerja: gambar dari data server (tanpa hitung ulang jadwal).
// Dipanggil ulang setelah bagian halaman ditukar (ganti area/team/tampilan).
// Modal detail item pekerjaan untuk kotak diagram alur.
function initTaskModal(items) {
  const modal = document.getElementById('taskModal');
  if (!modal) return;
  const title = document.getElementById('taskModalTitle');
  const sub = document.getElementById('taskModalSub');
  const body = document.getElementById('taskModalBody');
  const byId = new Map(items.map((item) => [String(item.id), item]));

  const row = (label, value) => {
    const wrap = document.createElement('div');
    const dt = document.createElement('dt');
    dt.textContent = label;
    const dd = document.createElement('dd');
    dd.textContent = value;
    wrap.append(dt, dd);
    return wrap;
  };

  document.querySelectorAll('.assignment-task[data-task-id]').forEach((button) => {
    button.addEventListener('click', () => {
      const item = byId.get(button.dataset.taskId);
      if (!item) return;
      title.textContent = `${item.scope} — ${item.type}`;
      sub.textContent = `${item.area} · ${item.startLabel} – ${item.endLabel}`;

      const grid = document.createElement('dl');
      grid.className = 'item-preview-grid task-detail-grid';
      grid.append(
        row('Cakupan', item.scope),
        row('Jenis pekerjaan', item.type),
        row('Area fasilitas', item.area),
        row('Periode', `${item.startLabel} – ${item.endLabel}`),
        row('Durasi', `${item.duration} hari kerja`),
        row('Sisa volume', `${item.remaining} ${item.uom}`),
        row('Kapasitas harian', `${item.capacity} ${item.uom}/hari`),
        row(
          'Status',
          `${item.chained ? 'Estafet otomatis' : 'Jadwal manual'}${item.cross ? ' · Lintas spesialisasi' : ''}`,
        ),
      );
      const itemSection = document.createElement('section');
      itemSection.className = 'item-preview-section';
      const itemTitle = document.createElement('h4');
      itemTitle.textContent = 'Item pekerjaan';
      itemSection.append(itemTitle, grid);

      const teamSection = document.createElement('section');
      teamSection.className = 'item-preview-section';
      const teamTitle = document.createElement('h4');
      teamTitle.textContent = 'Tim pelaksana';
      const teams = document.createElement('div');
      teams.className = 'gantt-detail-teams';
      (item.teams || []).forEach((team) => {
        const badge = document.createElement('span');
        badge.className = `badge ${team.cross ? 'badge-warning' : 'badge-primary'}`;
        badge.textContent = `${team.name} · ${team.headcount} orang`;
        teams.append(badge);
      });
      teamSection.append(teamTitle, teams);

      body.replaceChildren(itemSection, teamSection);
      modal.showModal();
    });
  });

  modal
    .querySelector('[data-action="close-task"]')
    .addEventListener('click', () => modal.close());
  modal.addEventListener('click', (event) => {
    if (event.target === modal) modal.close();
  });
}

function initWorkPlan() {
  const box = document.getElementById('workplanChart');
  const modal = document.getElementById('diagramModal');
  const modalBody = document.getElementById('diagramModalBody');
  const opener = document.getElementById('tlExpandBtn');

  // Layar penuh: pindahkan kanvas ke dialog, kembalikan saat ditutup.
  if (box && modal && modalBody && opener) {
    const homeParent = box.parentElement;
    const homeNext = box.nextElementSibling;
    const fit = () => box._workplanFit?.();
    opener.addEventListener('click', () => {
      if (!modal.open) {
        modalBody.append(box);
        modal.showModal();
      }
      requestAnimationFrame(() => {
        fit();
        box.querySelector('.assignment-flow-scroll, .gantt-scroll')?.focus();
      });
    });
    modal.querySelector('[data-action="close-diagram"]').addEventListener('click', () => modal.close());
    modal.addEventListener('click', (event) => {
      if (event.target === modal) modal.close();
    });
    modal.addEventListener('close', () => {
      homeParent.insertBefore(box, homeNext);
      fit();
      opener.focus();
    });
  }

  const dataEl = document.getElementById('workplanData');
  if (!box || !dataEl) return;

  let data;
  try {
    data = JSON.parse(dataEl.textContent);
  } catch {
    return;
  }
  const items = Array.isArray(data.items) ? data.items : [];
  initTaskModal(items);
  if (box.dataset.view !== 'GANTT' || !items.length) return;

  const NS = 'http://www.w3.org/2000/svg';
  const PAD_X = 14;
  const AXIS_H = 52;
  const ROW_H = 44;
  const ZOOM = { DAY: 38, WEEK: 12, MONTH: 5 };
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
  const WEEKDAYS = ['Min', 'Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab'];
  const offDates = new Set(data.off || []);
  const dayMs = 86400000;
  let zoom = 'MONTH';
  let selectedId = null;

  const parse = (iso) => {
    const [y, m, d] = iso.split('-').map(Number);
    return new Date(y, m - 1, d);
  };
  const toIso = (d) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const el = (name, attrs = {}, text) => {
    const node = document.createElementNS(NS, name);
    Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, String(value)));
    if (text != null) node.textContent = text;
    return node;
  };

  const starts = items.map((item) => parse(item.start));
  const ends = items.map((item) => parse(item.end));
  const minDate = new Date(Math.min(...starts));
  const maxDate = new Date(Math.max(...ends));
  const today = data.today ? parse(data.today) : null;

  box.replaceChildren();
  const shell = document.createElement('div');
  shell.className = 'gantt-shell';

  const head = document.createElement('div');
  head.className = 'gantt-head';
  const legend = document.createElement('div');
  legend.className = 'gantt-legend';
  [
    ['Tugas utama', 'var(--primary)'],
    ['Lintas spesialisasi', 'var(--warning)'],
    ['Hari nonkerja', 'var(--outline-variant)'],
    ['Hari ini', 'var(--error)'],
  ].forEach(([label, color]) => {
    const item = document.createElement('span');
    const swatch = document.createElement('i');
    swatch.style.background = color;
    item.append(swatch, document.createTextNode(label));
    legend.append(item);
  });

  const controls = document.createElement('div');
  controls.className = 'toolbar gantt-controls';
  const zoomGroup = document.createElement('div');
  zoomGroup.className = 'gran-group';
  zoomGroup.setAttribute('role', 'group');
  zoomGroup.setAttribute('aria-label', 'Skala waktu Linimasa Estafet');
  const zoomLabels = { DAY: 'Harian', WEEK: 'Mingguan', MONTH: 'Bulanan' };
  const zoomButtons = {};
  Object.keys(ZOOM).forEach((key) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'gran-btn';
    button.textContent = zoomLabels[key];
    button.setAttribute('aria-pressed', String(key === zoom));
    button.addEventListener('click', () => {
      zoom = key;
      render();
    });
    zoomButtons[key] = button;
    zoomGroup.append(button);
  });
  const todayButton = document.createElement('button');
  todayButton.type = 'button';
  todayButton.className = 'btn btn-secondary btn-sm';
  todayButton.textContent = 'Hari Ini';
  controls.append(zoomGroup, todayButton);
  head.append(legend, controls);

  const body = document.createElement('div');
  body.className = 'gantt-body';
  const labels = document.createElement('div');
  labels.className = 'gantt-labels';
  const labelsHead = document.createElement('div');
  labelsHead.className = 'gantt-labels-head';
  labelsHead.textContent = 'Cakupan & Item';
  const labelsList = document.createElement('div');
  labelsList.className = 'gantt-labels-list';
  labels.append(labelsHead, labelsList);

  const scroll = document.createElement('div');
  scroll.className = 'gantt-scroll';
  scroll.tabIndex = 0;
  scroll.setAttribute('role', 'region');
  scroll.setAttribute('aria-label', 'Linimasa pekerjaan');
  const axis = document.createElement('div');
  axis.className = 'gantt-axis';
  const bars = document.createElement('div');
  bars.className = 'gantt-bars';
  scroll.append(axis, bars);
  body.append(labels, scroll);

  const detail = document.createElement('div');
  detail.className = 'gantt-detail';
  detail.setAttribute('role', 'status');
  detail.hidden = true;

  const tip = document.createElement('div');
  tip.className = 'sc-tip';
  tip.setAttribute('role', 'tooltip');
  tip.hidden = true;

  shell.append(head, body, detail, tip);
  box.append(shell);

  const barById = new Map();
  const labelById = new Map();
  const rowById = new Map();
  const table = document.querySelector('.tl-table-wrap');
  const tableRows = new Map();
  document.querySelectorAll('.tl-table tbody tr[data-key]').forEach((row) => {
    const key = row.dataset.key;
    if (!tableRows.has(key)) tableRows.set(key, []);
    tableRows.get(key).push(row);
  });

  function positionTip(x, y) {
    const width = tip.offsetWidth;
    const height = tip.offsetHeight;
    let left = x + 14;
    let top = y - height - 12;
    if (left + width > window.innerWidth - 8) left = x - width - 14;
    if (left < 8) left = 8;
    if (top < 8) top = y + 16;
    if (top + height > window.innerHeight - 8) top = window.innerHeight - height - 8;
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
  }

  function showTip(item, x, y) {
    tip.replaceChildren();
    const title = document.createElement('strong');
    title.textContent = `${item.scope} — ${item.type}`;
    const teams = item.teams.map((team) => `${team.name} (${team.headcount})`).join(', ') || '-';
    const lines = [
      item.area,
      `${item.startLabel} → ${item.endLabel}`,
      `${item.duration} hari kerja · ${item.remaining} ${item.uom} sisa`,
      `Tim: ${teams}`,
      `Kapasitas: ${item.capacity} ${item.uom}/hari`,
    ];
    tip.append(title);
    lines.forEach((line, index) => {
      if (index) tip.append(document.createElement('br'));
      tip.append(document.createTextNode(line));
    });
    tip.hidden = false;
    tip.classList.add('on');
    positionTip(x, y);
  }

  function hideTip() {
    tip.classList.remove('on');
  }

  function renderDetail(item) {
    detail.replaceChildren();
    if (!item) {
      detail.hidden = true;
      return;
    }
    const main = document.createElement('div');
    main.className = 'gantt-detail-main';
    const title = document.createElement('strong');
    title.textContent = `${item.scope} — ${item.type}`;
    const meta = document.createElement('span');
    meta.textContent = `${item.area} · ${item.uom} · ${item.chained ? 'Estafet otomatis' : 'Manual'}`;
    main.append(title, meta);

    const stats = document.createElement('div');
    stats.className = 'gantt-detail-stats';
    [
      ['Periode', `${item.startLabel} – ${item.endLabel}`],
      ['Durasi', `${item.duration} hari kerja`],
      ['Sisa Qty', `${item.remaining} ${item.uom}`],
      ['Kapasitas', `${item.capacity} ${item.uom}/hari`],
    ].forEach(([label, value]) => {
      const cell = document.createElement('div');
      const small = document.createElement('span');
      small.textContent = label;
      const strong = document.createElement('strong');
      strong.textContent = value;
      cell.append(small, strong);
      stats.append(cell);
    });

    const teams = document.createElement('div');
    teams.className = 'gantt-detail-teams';
    item.teams.forEach((team) => {
      const badge = document.createElement('span');
      badge.className = `badge ${team.cross ? 'badge-warning' : 'badge-primary'}`;
      badge.textContent = `${team.name} · ${team.headcount} orang`;
      teams.append(badge);
    });

    detail.append(main, stats, teams);
    detail.hidden = false;
  }

  function select(id) {
    selectedId = selectedId === id ? null : id;
    barById.forEach((bar, key) => {
      const active = key === selectedId;
      bar.setAttribute('aria-pressed', String(active));
      bar.setAttribute('stroke', active ? 'var(--on-surface)' : 'none');
      bar.setAttribute('stroke-width', active ? 2 : 0);
    });
    rowById.forEach((row, key) => row.setAttribute('fill-opacity', key === selectedId ? 0.06 : 0));
    labelById.forEach((label, key) => label.classList.toggle('is-selected', key === selectedId));
    tableRows.forEach((rows, key) => {
      const active = key === String(selectedId);
      rows.forEach((row) => row.classList.toggle('selected', active));
      if (active && table) {
        // Gulir hanya isi tabel, bukan halaman; sisakan ruang untuk header sticky.
        const rowRect = rows[0].getBoundingClientRect();
        const wrapRect = table.getBoundingClientRect();
        const headHeight = table.querySelector('thead')?.offsetHeight || 0;
        const top = wrapRect.top + headHeight;
        if (rowRect.top < top || rowRect.bottom > wrapRect.bottom) {
          table.scrollTop += rowRect.top - top - 8;
        }
      }
    });
    renderDetail(items.find((item) => item.id === selectedId) || null);
  }

  function render() {
    hideTip();
    Object.entries(zoomButtons).forEach(([key, button]) =>
      button.setAttribute('aria-pressed', String(key === zoom)),
    );

    const dayW = ZOOM[zoom];
    const start = new Date(minDate);
    start.setDate(start.getDate() - 2);
    const end = new Date(maxDate);
    end.setDate(end.getDate() + 2);
    const totalDays = Math.max(1, Math.round((end - start) / dayMs) + 1);
    const width = PAD_X * 2 + totalDays * dayW;
    const barsHeight = Math.max(1, items.length) * ROW_H + 8;
    const dayX = (date) => PAD_X + Math.round((date - start) / dayMs) * dayW;
    const todayIndex = today ? Math.round((today - start) / dayMs) : -1;
    const todayInRange = todayIndex >= 0 && todayIndex < totalDays;

    todayButton.disabled = !todayInRange;

    // Sumbu waktu
    const axisSvg = el('svg', {
      viewBox: `0 0 ${width} ${AXIS_H}`,
      width,
      height: AXIS_H,
      role: 'img',
      'aria-label': 'Sumbu waktu Linimasa Estafet',
    });
    axisSvg.append(
      el('rect', { x: 0, y: 0, width, height: AXIS_H, fill: 'var(--surface-container)' }),
    );
    for (let index = 0; index < totalDays; index += 1) {
      const current = new Date(start);
      current.setDate(start.getDate() + index);
      if (offDates.has(toIso(current))) {
        axisSvg.append(
          el('rect', {
            class: 'gantt-off-band',
            x: PAD_X + index * dayW,
            y: 20,
            width: dayW,
            height: AXIS_H - 20,
          }),
        );
      }
      if (current.getDate() === 1 || index === 0) {
        const monthEnd = new Date(current.getFullYear(), current.getMonth() + 1, 0);
        const bandDays = Math.min(totalDays - index, Math.round((monthEnd - current) / dayMs) + 1);
        const bandWidth = Math.max(24, bandDays * dayW);
        axisSvg.append(
          el('rect', {
            x: (PAD_X + index * dayW).toFixed(1),
            y: 0,
            width: bandWidth.toFixed(1),
            height: 20,
            fill: 'var(--outline-variant)',
            'fill-opacity': 0.7,
          }),
        );
        const label = `${MONTHS[current.getMonth()]} ${current.getFullYear()}`;
        if (bandWidth >= label.length * 7) {
          axisSvg.append(
            el(
              'text',
              {
                x: (PAD_X + index * dayW + 6).toFixed(1),
                y: 14,
                'font-size': 10,
                'font-weight': 700,
                fill: 'var(--on-surface-variant)',
              },
              label,
            ),
          );
        }
      }
    }
    for (let index = 0; index < totalDays; index += 1) {
      const current = new Date(start);
      current.setDate(start.getDate() + index);
      const x = PAD_X + index * dayW;
      const isMonthStart = current.getDate() === 1;
      const isMonday = current.getDay() === 1;
      const show = zoom === 'DAY' ? true : zoom === 'WEEK' ? isMonday : isMonthStart;
      if (!show) continue;
      if (zoom !== 'DAY') {
        axisSvg.append(
          el('line', {
            x1: x.toFixed(1),
            y1: 20,
            x2: x.toFixed(1),
            y2: AXIS_H,
            stroke: 'var(--outline-variant)',
            'stroke-dasharray': '2 4',
          }),
        );
        axisSvg.append(
          el(
            'text',
            {
              x: (x + 3).toFixed(1),
              y: 37,
              'font-size': 9.5,
              'font-weight': 600,
              fill: 'var(--on-surface-variant)',
              'font-family': 'var(--font-mono)',
            },
            `${current.getDate()} ${MONTHS[current.getMonth()]}`,
          ),
        );
      } else {
        if (!isMonday) {
          axisSvg.append(
            el('line', {
              class: 'gantt-grid-line',
              x1: x,
              x2: x,
              y1: 20,
              y2: AXIS_H,
            }),
          );
        }
        axisSvg.append(
          el(
            'text',
            {
              x: (x + dayW / 2).toFixed(1),
              y: 34,
              'text-anchor': 'middle',
              'font-size': 9.5,
              fill: 'var(--on-surface-variant)',
            },
            WEEKDAYS[current.getDay()],
          ),
        );
        axisSvg.append(
          el(
            'text',
            {
              x: (x + dayW / 2).toFixed(1),
              y: 47,
              'text-anchor': 'middle',
              'font-size': 11,
              'font-weight': 600,
              fill: 'var(--on-surface-variant)',
              'font-family': 'var(--font-mono)',
            },
            String(current.getDate()),
          ),
        );
      }
    }
    if (todayInRange) {
      const x = PAD_X + todayIndex * dayW;
      axisSvg.append(
        el('line', {
          x1: x.toFixed(1),
          y1: 0,
          x2: x.toFixed(1),
          y2: AXIS_H,
          stroke: 'var(--error)',
          'stroke-width': 1.5,
          'stroke-dasharray': '4 3',
        }),
      );
      axisSvg.append(
        el('rect', {
          x: (x - 22).toFixed(1),
          y: 22,
          width: 44,
          height: 14,
          rx: 7,
          fill: 'var(--error)',
        }),
      );
      axisSvg.append(
        el(
          'text',
          {
            x: x.toFixed(1),
            y: 32,
            'text-anchor': 'middle',
            'font-size': 8.5,
            'font-weight': 700,
            fill: '#fff',
          },
          'Hari ini',
        ),
      );
    }
    axisSvg.append(
      el('line', {
        x1: PAD_X,
        y1: AXIS_H - 1,
        x2: width - PAD_X,
        y2: AXIS_H - 1,
        stroke: 'var(--outline)',
      }),
    );

    // Batang jadwal
    const barsSvg = el('svg', {
      viewBox: `0 0 ${width} ${barsHeight}`,
      width,
      height: barsHeight,
      role: 'group',
      'aria-label': 'Batang jadwal',
    });
    barsSvg.append(
      el('rect', { x: 0, y: 0, width, height: barsHeight, fill: 'var(--surface-container)' }),
    );
    if (zoom === 'DAY') {
      offDates.forEach((iso) => {
        const date = parse(iso);
        const index = Math.round((date - start) / dayMs);
        if (index < 0 || index >= totalDays) return;
        barsSvg.append(
          el('rect', {
            class: 'gantt-off-band',
            x: PAD_X + index * dayW,
            width: dayW,
            height: barsHeight,
          }),
        );
      });
    }
    for (let row = 1; row <= items.length; row += 1) {
      barsSvg.append(
        el('line', {
          class: 'gantt-grid-line',
          x1: 0,
          x2: width,
          y1: row * ROW_H,
          y2: row * ROW_H,
        }),
      );
    }
    if (todayInRange) {
      const x = PAD_X + todayIndex * dayW;
      barsSvg.append(
        el('line', {
          x1: x.toFixed(1),
          y1: 0,
          x2: x.toFixed(1),
          y2: barsHeight,
          stroke: 'var(--error)',
          'stroke-width': 1.5,
          'stroke-dasharray': '4 3',
        }),
      );
    }

    barById.clear();
    rowById.clear();
    items.forEach((item, index) => {
      const y = index * ROW_H;
      const startDate = parse(item.start);
      const endDate = parse(item.end);
      const x = dayX(startDate);
      const days = Math.max(1, Math.round((endDate - startDate) / dayMs) + 1);
      const barWidth = Math.max(10, days * dayW - 2);
      const label = zoom === 'DAY' ? `${item.teamNames} · ${item.duration} hk` : item.teamNames;

      const highlight = el('rect', {
        x: PAD_X - 2,
        y: y + 4,
        width: width - PAD_X * 2 + 4,
        height: ROW_H - 8,
        rx: 4,
        fill: 'var(--primary)',
        'fill-opacity': 0,
      });
      const bar = el('rect', {
        class: 'gantt-bar',
        x: x.toFixed(1),
        y: y + 10,
        width: barWidth.toFixed(1),
        height: 24,
        rx: 5,
        fill: item.cross ? 'var(--warning)' : 'var(--primary)',
        stroke: 'none',
        'stroke-width': 0,
        tabindex: 0,
        role: 'button',
        'aria-pressed': String(item.id === selectedId),
        'aria-label': `${item.scope} ${item.type}, ${item.startLabel} sampai ${item.endLabel}, ${item.duration} hari kerja, tim ${item.teamNames}`,
      });
      bar.addEventListener('mouseenter', (event) => showTip(item, event.clientX, event.clientY));
      bar.addEventListener('mousemove', (event) => positionTip(event.clientX, event.clientY));
      bar.addEventListener('mouseleave', hideTip);
      bar.addEventListener('focus', () => {
        const rect = bar.getBoundingClientRect();
        showTip(item, rect.left + rect.width / 2, rect.top);
      });
      bar.addEventListener('blur', hideTip);
      bar.addEventListener('click', () => select(item.id));
      bar.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          select(item.id);
        }
      });

      barsSvg.append(highlight, bar);
      if (barWidth > label.length * 6.2 + 12) {
        barsSvg.append(
          el(
            'text',
            {
              x: (x + barWidth / 2).toFixed(1),
              y: y + 26,
              'text-anchor': 'middle',
              'font-size': 9,
              'font-weight': 700,
              fill: '#fff',
              'pointer-events': 'none',
            },
            label,
          ),
        );
      } else {
        const approx = label.length * 5.6;
        let textX = x + barWidth + 7;
        let anchor = 'start';
        if (textX + approx > width - PAD_X) {
          textX = x - 7;
          anchor = 'end';
        }
        barsSvg.append(
          el(
            'text',
            {
              x: textX.toFixed(1),
              y: y + 26,
              'text-anchor': anchor,
              'font-size': 9,
              'font-weight': 600,
              fill: 'var(--on-surface-variant)',
              'font-family': 'var(--font-mono)',
              'pointer-events': 'none',
            },
            label,
          ),
        );
      }
      barById.set(item.id, bar);
      rowById.set(item.id, highlight);
    });

    axis.replaceChildren(axisSvg);
    bars.replaceChildren(barsSvg);

    labelsList.replaceChildren();
    labelById.clear();
    items.forEach((item) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'gantt-label';
      button.classList.toggle('is-selected', item.id === selectedId);
      button.setAttribute('aria-pressed', String(item.id === selectedId));
      button.title = `${item.scope} — ${item.type}`;
      const name = document.createElement('span');
      name.className = 'gantt-label-name';
      name.textContent = item.scope;
      const meta = document.createElement('span');
      meta.className = 'gantt-label-meta';
      meta.textContent = `${item.type}${item.chained ? ' / Estafet' : ''}${item.cross ? ' / Lintas' : ''}`;
      button.append(name, meta);
      button.addEventListener('click', () => select(item.id));
      labelById.set(item.id, button);
      labelsList.append(button);
    });

    todayButton.onclick = () => {
      if (!todayInRange) return;
      scroll.scrollLeft = Math.max(0, (PAD_X + todayIndex * dayW) - scroll.clientWidth / 2);
    };

    // Label kiri ikut bergulir vertikal dengan area chart; scrollbar horizontal tetap di chart.
    fitLabels();
  }

  function fitLabels() {
    // Ukur saat ini juga: menunda ke rAF membuat kolom label melompat setelah
    // frame pertama tampil (terlihat seperti diagram berkedip).
    labelsList.style.paddingBottom = '0px';
    labelsList.style.paddingBottom = `${scroll.offsetHeight - scroll.clientHeight + 8}px`;
  }

  // Dipakai saat kanvas dipindah ke layar penuh (ukuran kontainer berubah).
  box._workplanFit = fitLabels;

  let syncing = false;
  const syncFrom = (source, target) => () => {
    if (syncing) return;
    syncing = true;
    const max = Math.max(0, target.scrollHeight - target.clientHeight);
    target.scrollTop = Math.min(Math.max(0, source.scrollTop), max);
    requestAnimationFrame(() => {
      syncing = false;
    });
  };
  scroll.addEventListener('scroll', syncFrom(scroll, labelsList), { passive: true });
  scroll.addEventListener('scroll', hideTip, { passive: true });
  labelsList.addEventListener('scroll', syncFrom(labelsList, scroll));

  render();
}

initWorkPlan();
viewSwapper('view-work-plan', {
  onSwap: initWorkPlan,
  message: (link) =>
    link.classList.contains('gran-btn') ? `Tampilan: ${link.textContent.trim()}.` : '',
});