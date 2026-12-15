(() => {
  // --- Utilitas (dipakai ulang setiap inisialisasi) ----------------------
  function openDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
    }
  }

  function clearErrors(form) {
    if (!form) return;
    form.querySelectorAll('.field-error').forEach((node) => {
      node.hidden = true;
      node.textContent = '';
    });
    form.querySelectorAll('[aria-invalid]').forEach((node) => {
      node.removeAttribute('aria-invalid');
      node.removeAttribute('aria-describedby');
    });
  }

  function showError(id, message) {
    const err = document.getElementById(id + 'Err');
    const input = document.getElementById(id);
    if (!err) return;
    err.textContent = message || '';
    err.hidden = !message;
    if (input) {
      if (message) input.setAttribute('aria-invalid', 'true');
      else input.removeAttribute('aria-invalid');
    }
  }

  // --- Kebab menus ---------------------------------------------------------
  function closeMenus(except) {
    document.querySelectorAll('.kebab-menu').forEach((menu) => {
      if (menu === except) return;
      menu.hidden = true;
      menu.closest('.kebab-wrap')?.querySelector('.kebab')?.setAttribute('aria-expanded', 'false');
    });
  }

  document.addEventListener('click', () => closeMenus());
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeMenus();
  });

  // --- Inisialisasi halaman ------------------------------------------------
  // Dipanggil ulang setelah isi <main> ditukar saat pindah tab Area Fasilitas.
  function initPlanning() {
    const planningNode = document.getElementById('planningData');
    const planning = planningNode ? JSON.parse(planningNode.textContent) : null;

    function replaceId(base, id) {
      return base.replace(/\/0(\/|$)/, `/${id}$1`);
    }

    function findScope(scopeId) {
      const card = document.querySelector(`[data-planning-scope="${CSS.escape(String(scopeId))}"]`);
      return card ? { id: scopeId, name: card.querySelector('.scope-title h4')?.textContent || '' } : null;
    }

    document.querySelectorAll('.kebab').forEach((button) => {
      button.addEventListener('click', (event) => {
        event.stopPropagation();
        const wrap = button.closest('.kebab-wrap');
        const menu = wrap?.querySelector('.kebab-menu');
        if (!menu) return;
        const willOpen = menu.hidden;
        closeMenus(menu);
        menu.hidden = !willOpen;
        button.setAttribute('aria-expanded', String(willOpen));
        if (willOpen) menu.querySelector('.kebab-item:not([disabled])')?.focus();
      });
    });

    // --- Area modal --------------------------------------------------------
    const areaModal = document.getElementById('areaModal');
    const areaForm = document.getElementById('areaForm');
    if (areaForm && !areaForm.dataset.createUrl) areaForm.dataset.createUrl = areaForm.action;

    document.querySelectorAll('[data-open-area]').forEach((button) => {
      button.addEventListener('click', () => {
        if (!areaModal) return;
        closeMenus();
        clearErrors(areaForm);
        const areaId = button.dataset.areaId;
        const title = document.getElementById('areaTitle');
        if (areaId && planning) {
          const area = planning.areas.find((a) => String(a.id) === String(areaId));
          title.textContent = 'Edit Area Fasilitas';
          areaForm.action = replaceId(planning.areaUpdateBase, areaId);
          areaForm.querySelector('#areaName').value = area ? area.name : '';
          areaForm.querySelector('#areaDescription').value = area ? area.description : '';
        } else {
          title.textContent = 'Tambah Area Fasilitas';
          areaForm.action = areaForm.dataset.createUrl;
          areaForm.querySelector('#areaName').value = '';
          areaForm.querySelector('#areaDescription').value = '';
        }
        openDialog(areaModal);
      });
    });

    // --- Scope modal -------------------------------------------------------
    const scopeModal = document.getElementById('scopeModal');
    const scopeForm = document.getElementById('scopeForm');
    if (scopeForm && !scopeForm.dataset.createUrl) scopeForm.dataset.createUrl = scopeForm.action;

    document.querySelectorAll('[data-open-scope]').forEach((button) => {
      button.addEventListener('click', () => {
        if (!scopeModal) return;
        closeMenus();
        clearErrors(scopeForm);
        const scopeId = button.dataset.scopeId;
        const title = document.getElementById('scopeTitle');
        if (scopeId) {
          const scope = findScope(scopeId);
          title.textContent = 'Edit Cakupan';
          scopeForm.action = replaceId(planning.scopeUpdateBase, scopeId);
          scopeForm.querySelector('#scopeName').value = scope ? scope.name : '';
          scopeForm.querySelector('#scopeSequence').value = scope ? scope.sequence : '';
        } else {
          title.textContent = 'Tambah Cakupan';
          scopeForm.action = scopeForm.dataset.createUrl;
          scopeForm.querySelector('#scopeName').value = '';
          scopeForm.querySelector('#scopeSequence').value = scopeForm.querySelector('#scopeSequence').max || '';
        }
        openDialog(scopeModal);
      });
    });

    // --- Item modal --------------------------------------------------------
    const itemModal = document.getElementById('itemModal');
    const itemForm = document.getElementById('itemForm');
    if (itemForm && !itemForm.dataset.createUrl) itemForm.dataset.createUrl = itemForm.action;

    function currentTeams() {
      return [...itemForm.querySelectorAll('input[name="team_ids"]:checked')].map((x) => x.value);
    }

    let previewSeq = 0;

    function schedulePreview() {
      if (!itemForm || !planning) return;
      const typeSel = document.getElementById('itemTypeId');
      const uom = typeSel.options[typeSel.selectedIndex]?.dataset.uom || '';
      const qty = Number(document.getElementById('itemQty').value) || 0;
      const installed = Number(document.getElementById('itemInstalled').value) || 0;
      const remaining = Math.max(0, qty - installed);
      document.getElementById('itemRemaining').value = `${remaining} ${uom}`;
      document.getElementById('itemTeamCount').textContent = `${currentTeams().length} tim dipilih`;

      const body = new URLSearchParams();
      body.set('csrf_token', planning.csrf || '');
      body.set('item_id', document.getElementById('itemId').value || '');
      body.set('scope_id', document.getElementById('itemScopeId').value || '0');
      body.set('type_id', typeSel.value || '0');
      body.set('qty_target', document.getElementById('itemQty').value || '');
      body.set('installed_to_date', document.getElementById('itemInstalled').value || '');
      body.set('daily_plan_per_team', document.getElementById('itemDailyPlan').value || '');
      body.set('is_overridden', document.getElementById('itemOverride').checked ? '1' : '0');
      body.set('planned_start_date', document.getElementById('itemStart').value || '');
      currentTeams().forEach((t) => body.append('team_ids', t));

      const seq = ++previewSeq;
      fetch(planning.previewUrl, {
        method: 'POST',
        headers: { 'content-type': 'application/x-www-form-urlencoded' },
        body,
      })
        .then((r) => r.json())
        .then((data) => {
          if (seq !== previewSeq || !data.ok) return;
          const p = data.preview;
          const tgl = p.end
            ? new Date(`${p.end}T00:00:00`).toLocaleDateString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' })
            : 'Belum dijadwalkan';
          document.getElementById('itemPreview').innerHTML = `
            <div><dt>Volume item</dt><dd>${p.qty / 1000} ${p.uom}</dd></div>
            <div><dt>Bobot otomatis</dt><dd>${p.weight.toFixed(2).replace('.', ',')}%</dd></div>
            <div><dt>Kapasitas ${p.team_count} tim</dt><dd>${p.capacity / 1000} ${p.uom}/hari</dd></div>
            <div><dt>Estimasi durasi</dt><dd>${p.duration} hari kerja</dd></div>
            <div><dt>Estimasi selesai</dt><dd>${tgl}</dd></div>`;
        })
        .catch(() => {});
    }

    function toggleStartField() {
      const manual = document.getElementById('itemOverride').checked;
      const field = document.getElementById('itemStartField');
      field.hidden = !manual;
      document.getElementById('itemStart').disabled = !manual;
    }

    document.querySelectorAll('[data-open-item]').forEach((button) => {
      button.addEventListener('click', () => {
        if (!itemModal) return;
        closeMenus();
        clearErrors(itemForm);
        const itemId = button.dataset.itemId;
        const scopeId = button.dataset.scopeId;
        document.getElementById('itemScopeId').value = scopeId;
        const sub = document.getElementById('itemSub');
        const scope = findScope(scopeId);
        sub.textContent = scope ? `Cakupan: ${scope.name}` : '';
        const title = document.getElementById('itemTitle');

        if (itemId && planning && planning.items[itemId]) {
          const item = planning.items[itemId];
          title.textContent = 'Edit Item Pekerjaan';
          itemForm.action = replaceId(planning.itemUpdateBase, itemId);
          document.getElementById('itemId').value = itemId;
          document.getElementById('itemTypeId').value = String(item.typeId);
          document.getElementById('itemQty').value = item.qty / 1000;
          document.getElementById('itemInstalled').value = item.installed / 1000;
          document.getElementById('itemDailyPlan').value = item.daily / 1000;
          document.getElementById('itemOverride').checked = !!item.overridden;
          document.getElementById('itemStart').value = item.start || '';
          itemForm.querySelectorAll('input[name="team_ids"]').forEach((box) => {
            box.checked = item.teamIds.map(String).includes(box.value);
          });
        } else {
          title.textContent = 'Tambah Item Pekerjaan';
          itemForm.action = itemForm.dataset.createUrl;
          itemForm.reset();
          document.getElementById('itemId').value = '';
          document.getElementById('itemScopeId').value = scopeId;
          document.getElementById('itemInstalled').value = '0';
          document.getElementById('itemOverride').checked = false;
        }
        toggleStartField();
        schedulePreview();
        openDialog(itemModal);
      });
    });

    if (itemForm) {
      ['itemQty', 'itemInstalled', 'itemDailyPlan'].forEach((id) => {
        document.getElementById(id).addEventListener('input', schedulePreview);
      });
      document.getElementById('itemTypeId').addEventListener('change', schedulePreview);
      document.getElementById('itemOverride').addEventListener('change', () => {
        toggleStartField();
        schedulePreview();
      });
      document.getElementById('itemStart').addEventListener('change', schedulePreview);
      itemForm.querySelectorAll('input[name="team_ids"]').forEach((box) => {
        box.addEventListener('change', schedulePreview);
      });
    }

    // --- Confirm (delete / move) -------------------------------------------
    const confirmModal = document.getElementById('confirmModal');
    const confirmForm = document.getElementById('confirmForm');
    function confirmAction(title, body, label, url) {
      if (!confirmModal || !confirmForm) return;
      document.getElementById('confirmTitle').textContent = title;
      document.getElementById('confirmBody').textContent = body;
      const confirmBtn = document.getElementById('confirmBtn');
      confirmBtn.textContent = label;
      confirmBtn.classList.toggle('btn-danger', label.startsWith('Hapus'));
      confirmBtn.classList.toggle('btn-primary', !label.startsWith('Hapus'));
      confirmForm.action = url;
      openDialog(confirmModal);
    }

    document.querySelectorAll('[data-delete-area]').forEach((button) => {
      button.addEventListener('click', () => {
        closeMenus();
        const id = button.dataset.areaId;
        confirmAction(
          'Hapus area?',
          `Area "${button.dataset.areaName}" beserta cakupan dan item di dalamnya akan dihapus. Tindakan ini tidak dapat dibatalkan.`,
          'Hapus Area',
          replaceId(planning.areaDeleteBase, id),
        );
      });
    });

    document.querySelectorAll('[data-delete-scope]').forEach((button) => {
      button.addEventListener('click', () => {
        closeMenus();
        confirmAction(
          'Hapus cakupan?',
          `Cakupan "${button.dataset.scopeName}" beserta item pekerjaan di dalamnya akan dihapus.`,
          'Hapus Cakupan',
          replaceId(planning.scopeDeleteBase, button.dataset.scopeId),
        );
      });
    });

    document.querySelectorAll('[data-delete-item]').forEach((button) => {
      button.addEventListener('click', () => {
        closeMenus();
        confirmAction(
          'Hapus item?',
          `Item "${button.dataset.itemName}" akan dihapus dari cakupan ini.`,
          'Hapus Item',
          replaceId(planning.itemDeleteBase, button.dataset.itemId),
        );
      });
    });

    document.querySelectorAll('[data-move-scope]').forEach((button) => {
      button.addEventListener('click', () => {
        closeMenus();
        const form = document.createElement('form');
        form.method = 'post';
        form.action = replaceId(planning.scopeMoveBase, button.dataset.scopeId);
        const csrf = document.createElement('input');
        csrf.type = 'hidden';
        csrf.name = 'csrf_token';
        csrf.value = planning.csrf || '';
        form.appendChild(csrf);
        const area = document.createElement('input');
        area.type = 'hidden';
        area.name = 'area';
        area.value = planning.currentArea || '';
        form.appendChild(area);
        const dir = document.createElement('input');
        dir.type = 'hidden';
        dir.name = 'direction';
        dir.value = button.dataset.direction;
        form.appendChild(dir);
        document.body.appendChild(form);
        button.classList.add('is-loading');
        button.disabled = true;
        document.body.setAttribute('aria-busy', 'true');
        form.submit();
      });
    });

    // --- Client-side search -------------------------------------------------
    const search = document.getElementById('planningSearch');
    if (search) {
      search.addEventListener('input', () => {
        const q = search.value.trim().toLowerCase();
        let anyVisible = false;
        document.querySelectorAll('[data-planning-scope]').forEach((card) => {
          let scopeHasMatch = false;
          card.querySelectorAll('[data-item-row]').forEach((row) => {
            const match = !q || row.dataset.search.includes(q);
            row.hidden = !match;
            if (match) scopeHasMatch = true;
          });
          card.hidden = !!q && !scopeHasMatch;
          if (!card.hidden) anyVisible = true;
        });
        const empty = document.getElementById('planningSearchEmpty');
        if (empty) empty.hidden = !q || anyVisible;
      });
    }

    // --- Reopen modal after server validation error -------------------------
    document.querySelectorAll('dialog[data-open]').forEach((dialog) => {
      openDialog(dialog);
      dialog.querySelector('input:not([type="hidden"]), select, textarea')?.focus();
      if (dialog === itemModal) {
        toggleStartField();
        schedulePreview();
      }
    });
  }

  // --- Ganti tab Area Fasilitas tanpa reload halaman ------------------------
  window.initPlanning = initPlanning;
  initPlanning();
  viewSwapper('main', {
    onSwap: initPlanning,
    message: (link) => `Area fasilitas ${link.textContent.trim()} dipilih.`,
  });
})();
