// Layar penuh Rencana Area: pindahkan kanvas ke dialog, kembalikan saat ditutup.
// Dipanggil ulang setelah bagian halaman ditukar (ganti area).
function initAreaPlan() {
  const box = document.getElementById('areaPlanBox');
  const modal = document.getElementById('diagramModal');
  const body = document.getElementById('diagramModalBody');
  const opener = document.getElementById('apExpandBtn');
  if (!box || !modal || !body || !opener) return;

  const homeParent = box.parentElement;
  const homeNext = box.nextElementSibling;
  opener.addEventListener('click', () => {
    if (!modal.open) {
      body.append(box);
      modal.showModal();
    }
  });
  modal.querySelector('[data-action="close-diagram"]').addEventListener('click', () => modal.close());
  modal.addEventListener('click', (event) => {
    if (event.target === modal) modal.close();
  });
  modal.addEventListener('close', () => {
    homeParent.insertBefore(box, homeNext);
    opener.focus();
  });
}

// Modal detail cakupan: daftar item pekerjaan yang dikerjakan tim di dalamnya.
function initScopeModal() {
  const modal = document.getElementById('apScopeModal');
  const dataEl = document.getElementById('areaPlanData');
  if (!modal || !dataEl) return;
  let scopes;
  try {
    scopes = JSON.parse(dataEl.textContent);
  } catch {
    return;
  }
  if (!Array.isArray(scopes)) return;

  const byId = new Map(scopes.map((scope) => [String(scope.id), scope]));
  const title = document.getElementById('apScopeModalTitle');
  const body = document.getElementById('apScopeModalBody');

  const cell = (tag, text, className) => {
    const el = document.createElement(tag);
    el.textContent = text;
    if (className) el.className = className;
    return el;
  };

  function openScope(scope) {
    title.textContent = scope.name;

    const meta = document.createElement('dl');
    meta.className = 'ap-scope-meta';
    [
      ['Area Fasilitas', scope.area],
      ['Periode', scope.period === '-' ? 'Belum terjadwal' : scope.period],
      ['Durasi', `${scope.workdays} hari kerja terjadwal`],
      ['Bobot', `${scope.weight}%`],
    ].forEach(([label, value]) => {
      const wrap = document.createElement('div');
      wrap.append(cell('dt', label), cell('dd', value));
      meta.append(wrap);
    });

    const items = Array.isArray(scope.items) ? scope.items : [];
    const section = document.createElement('section');
    section.className = 'ap-scope-section';
    const heading = cell('h4', 'Item Pekerjaan');
    heading.id = 'apScopeItemsTitle';
    section.setAttribute('aria-labelledby', heading.id);
    section.append(heading);
    if (items.length) {
      const wrap = document.createElement('div');
      wrap.className = 'table-wrap ap-scope-items-wrap';
      const table = document.createElement('table');
      table.className = 'grid ap-scope-items stacked';
      // Keep table semantics when the narrow layout stacks rows and cells.
      table.setAttribute('role', 'table');
      table.setAttribute('aria-labelledby', heading.id);
      const head = document.createElement('thead');
      head.setAttribute('role', 'rowgroup');
      const headRow = document.createElement('tr');
      headRow.setAttribute('role', 'row');
      ['Jenis Item Pekerjaan', 'Target', 'Terpasang', 'Sisa', 'Tim Pelaksana'].forEach(
        (label, index) => {
          const th = cell('th', label, index > 0 && index < 4 ? 'num' : '');
          th.scope = 'col';
          th.setAttribute('role', 'columnheader');
          headRow.append(th);
        },
      );
      head.append(headRow);
      const tbody = document.createElement('tbody');
      tbody.setAttribute('role', 'rowgroup');
      items.forEach((item) => {
        const tr = document.createElement('tr');
        tr.setAttribute('role', 'row');
        [
          ['Jenis Item Pekerjaan', item.type, ''],
          ['Target', `${item.target} ${item.uom}`, 'num'],
          ['Terpasang', `${item.installed} ${item.uom}`, 'num'],
          ['Sisa', `${item.remaining} ${item.uom}`, 'num'],
          ['Tim Pelaksana', item.teams.join(', ') || '-', ''],
        ].forEach(([label, text, className]) => {
          const td = cell('td', text, className);
          td.setAttribute('role', 'cell');
          td.dataset.label = label;
          tr.append(td);
        });
        tbody.append(tr);
      });
      table.append(head, tbody);
      wrap.append(table);
      section.append(wrap);
    } else {
      section.append(cell('p', 'Belum ada item pekerjaan pada cakupan ini.', 'ap-scope-empty'));
    }

    body.replaceChildren(meta, section);
    modal.showModal();
  }

  document.querySelectorAll('.ap-scope-node[data-scope-id]').forEach((node) => {
    node.addEventListener('click', () => {
      const scope = byId.get(node.dataset.scopeId);
      if (scope) openScope(scope);
    });
  });

  modal
    .querySelector('[data-action="close-scope"]')
    .addEventListener('click', () => modal.close());
  modal.addEventListener('click', (event) => {
    if (event.target === modal) modal.close();
  });
}

function initScopeGroups() {
  document.querySelectorAll('.ap-scope-group').forEach((group) => {
    const toggle = group.querySelector('.ap-scope-toggle');
    const rows = group.querySelectorAll('.ap-scope-row');
    toggle.addEventListener('click', () => {
      const collapse = toggle.getAttribute('aria-expanded') === 'true';
      rows.forEach((row) => { row.hidden = collapse; });
      toggle.setAttribute('aria-expanded', String(!collapse));
    });
    group.querySelector('[data-ap-group-label]').hidden = true;
    toggle.hidden = false;
  });
}

function initAreaPlanView() {
  initAreaPlan();
  initScopeModal();
  initScopeGroups();
}

initAreaPlanView();
viewSwapper('view-area-plan', { onSwap: initAreaPlanView });