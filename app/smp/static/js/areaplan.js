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
  const sub = document.getElementById('apScopeModalSub');
  const body = document.getElementById('apScopeModalBody');

  const cell = (tag, text, className) => {
    const el = document.createElement(tag);
    el.textContent = text;
    if (className) el.className = className;
    return el;
  };

  function openScope(scope) {
    title.textContent = scope.name;
    sub.textContent = `${scope.area} · ${scope.code}`;

    const meta = document.createElement('dl');
    meta.className = 'ap-scope-meta';
    [
      ['Area fasilitas', scope.area],
      ['Urutan', String(scope.sequence)],
      ['Bobot', `${scope.weight}%`],
      ['Periode', scope.period],
    ].forEach(([label, value]) => {
      const wrap = document.createElement('div');
      wrap.append(cell('dt', label), cell('dd', value));
      meta.append(wrap);
    });

    const items = Array.isArray(scope.items) ? scope.items : [];
    const wrap = document.createElement('div');
    wrap.className = 'table-wrap ap-scope-items-wrap';
    if (items.length) {
      const table = document.createElement('table');
      table.className = 'grid ap-scope-items stacked';
      const head = document.createElement('thead');
      const headRow = document.createElement('tr');
      ['Jenis pekerjaan', 'Target', 'Terpasang', 'Sisa', 'Tim pelaksana'].forEach(
        (label, index) =>
          headRow.append(cell('th', label, index > 0 && index < 4 ? 'num' : '')),
      );
      head.append(headRow);
      const tbody = document.createElement('tbody');
      items.forEach((item) => {
        const tr = document.createElement('tr');
        [
          ['Jenis pekerjaan', item.type, ''],
          ['Target', `${item.target} ${item.uom}`, 'num'],
          ['Terpasang', `${item.installed} ${item.uom}`, 'num'],
          ['Sisa', `${item.remaining} ${item.uom}`, 'num'],
          ['Tim pelaksana', item.teams.join(', ') || '-', ''],
        ].forEach(([label, text, className]) => {
          const td = cell('td', text, className);
          td.dataset.label = label;
          tr.append(td);
        });
        tbody.append(tr);
      });
      table.append(head, tbody);
      wrap.append(table);
    } else {
      wrap.append(cell('p', 'Belum ada item pekerjaan pada cakupan ini.', 'ap-scope-empty'));
    }

    body.replaceChildren(meta, wrap);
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

initAreaPlan();
initScopeModal();
viewSwapper('view-area-plan', { onSwap: () => { initAreaPlan(); initScopeModal(); } });