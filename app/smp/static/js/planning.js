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
    form.querySelectorAll('[aria-invalid]').forEach((node) => node.removeAttribute('aria-invalid'));
    form.querySelectorAll('[aria-describedby]').forEach((node) => {
      const ids = node.getAttribute('aria-describedby').split(' ').filter((id) =>
        !form.querySelector(`#${CSS.escape(id)}`)?.matches('.field-error'));
      if (ids.length) node.setAttribute('aria-describedby', ids.join(' '));
      else node.removeAttribute('aria-describedby');
    });
  }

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
      return card ? { id: scopeId, name: card.querySelector('.scope-title h3')?.textContent || '' } : null;
    }

    // --- Area modal --------------------------------------------------------
    const areaModal = document.getElementById('areaModal');
    const areaForm = document.getElementById('areaForm');
    if (areaForm && !areaForm.dataset.createUrl) areaForm.dataset.createUrl = areaForm.action;

    document.querySelectorAll('[data-open-area]').forEach((button) => {
      button.addEventListener('click', () => {
        if (!areaModal) return;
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
        clearErrors(scopeForm);
        const scopeId = button.dataset.scopeId;
        const title = document.getElementById('scopeTitle');
        if (scopeId) {
          const scope = findScope(scopeId);
          title.textContent = 'Edit Cakupan';
          scopeForm.action = replaceId(planning.scopeUpdateBase, scopeId);
          scopeForm.querySelector('#scopeName').value = scope ? scope.name : '';
        } else {
          title.textContent = 'Tambah Cakupan';
          scopeForm.action = scopeForm.dataset.createUrl;
          scopeForm.querySelector('#scopeName').value = '';
        }
        openDialog(scopeModal);
      });
    });

    // --- Item modal --------------------------------------------------------
    const itemModal = document.getElementById('itemModal');
    const itemForm = document.getElementById('itemForm');
    if (itemForm && !itemForm.dataset.createUrl) itemForm.dataset.createUrl = itemForm.action;

    function currentTeams() {
      return [...itemForm.querySelectorAll('[data-team-rate]:not([hidden])')].map((row) => row.dataset.teamRate);
    }

    function teamRateRow(id) {
      return itemForm.querySelector(`[data-team-rate="${CSS.escape(id)}"]`);
    }

    function appendTeamCard(id) {
      const card = teamRateRow(id);
      if (!card) return;
      const list = card.parentElement;
      if (list.moveBefore) list.moveBefore(card, null);
      else list.append(card);
    }

    // Hanya tim yang dicentang mengirim produksi harian dan tanggal penugasan.
    function syncTeamRates() {
      if (!itemForm) return;
      let anyChecked = false;
      itemForm.querySelectorAll('input[name="team_ids"]').forEach((box) => {
        const row = teamRateRow(box.value);
        const checked = box.checked;
        if (checked) anyChecked = true;
        if (!row) return;
        row.hidden = !checked;
        const start = row.querySelector('[data-team-start]');
        if (checked && !start.value && !start.defaultValue && !start.hasAttribute('aria-invalid')) {
          start.value = itemForm.dataset.defaultStart || '';
          start.defaultValue = start.value;
        }
        row.querySelectorAll('input').forEach((input) => { input.disabled = !checked; });
        row.querySelector('input[type="number"]').required = checked;
        start.required = checked;
        const toggle = row.querySelector('[data-team-end-toggle]');
        const field = row.querySelector('[data-team-end-field]');
        const end = field.querySelector('input');
        field.hidden = !toggle.checked;
        end.disabled = !checked || !toggle.checked;
        end.required = checked && toggle.checked;
        // An explicit blank removes a saved bound; an omitted field preserves it.
        row.querySelector('[data-team-end-clear]').disabled = !checked || toggle.checked;
      });
      const panel = document.getElementById('itemTeamRates');
      if (panel) panel.hidden = !anyChecked;
      refreshRateSummary();
    }

    function selectedUom() {
      const select = document.getElementById('itemTypeId');
      return select?.options[select.selectedIndex]?.dataset.uom || '';
    }

    // Satuan dan total mengikuti jenis pekerjaan + tim yang dicentang.
    function refreshRateSummary() {
      if (!itemForm) return;
      const uom = selectedUom();
      document.querySelectorAll('[data-rate-unit]').forEach((el) => {
        el.textContent = `${uom || 'Satuan'}/hari`;
      });
      const inputs = [...itemForm.querySelectorAll('#itemTeamRates input[type="number"]:enabled')];
      const total = inputs.reduce((sum, input) => sum + (Number(input.value) || 0), 0);
      const totalEl = document.getElementById('itemRateTotal');
      if (!totalEl) return;
      totalEl.textContent = total > 0
        ? `${total.toLocaleString('id-ID', { maximumFractionDigits: 3 })} ${uom || 'satuan'}/hari`
        : '—';
    }

    let previewSeq = 0;
    const number = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 3 });
    const percent = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

    function renderPreview(entries) {
      const preview = itemForm.querySelector('#itemPreview');
      preview.replaceChildren(...entries.map(([label, value, className]) => {
        const pair = document.createElement('div');
        const dt = document.createElement('dt');
        const dd = document.createElement('dd');
        dt.textContent = label;
        if (typeof value === 'string') dd.textContent = value;
        else dd.append(value);
        pair.append(dt, dd);
        if (className) pair.className = className;
        if (label === 'Status') pair.className = 'preview-placeholder';
        return pair;
      }));
    }

    function renderConflicts(conflicts) {
      const byTeam = new Map();
      const formatDate = (date) => new Date(`${date}T00:00:00`).toLocaleDateString('id-ID', {
        day: 'numeric', month: 'short', year: 'numeric',
      });
      for (const { team_id, item, start, end, days } of conflicts) {
        const key = String(team_id);
        if (!byTeam.has(key)) byTeam.set(key, []);
        const row = document.createElement('li');
        const range = start === end ? formatDate(start) : `${formatDate(start)} – ${formatDate(end)}`;
        row.textContent = `${item}, ${range} (${days} hari kerja)`;
        byTeam.get(key).push(row);
      }
      itemForm.querySelectorAll('[data-team-rate]').forEach((card) => {
        const notice = card.querySelector('[data-team-conflict]');
        const rows = byTeam.get(card.dataset.teamRate) || [];
        notice.querySelector('ul').replaceChildren(...rows);
        notice.hidden = !rows.length;
      });
    }

    function renderCapacityNote(unallocated, uom) {
      const note = itemForm.querySelector('#itemCapacityNote');
      note.hidden = !(unallocated > 0);
      note.textContent = note.hidden ? '' :
        `Kapasitas terjadwal tidak cukup. Volume belum terjadwal: ${number.format(unallocated / 1000)} ${uom}.`;
    }

    // A native date input cannot display a malformed value from a rejected POST.
    // Keep its server error until the user edits that field, even if preview sees it as blank.
    const rejectedDates = new Set(Array.from(itemForm?.querySelectorAll('[data-team-window][aria-invalid]') ?? [])
      .filter((input) => !input.value && input.defaultValue));

    function renderTeamWindowErrors(errors) {
      itemForm.querySelectorAll('[data-team-window]:enabled').forEach((input) => {
        const message = errors[input.name] || '';
        if (!message && rejectedDates.has(input)) return;
        const error = itemForm.querySelector(`#${CSS.escape(input.id)}_error`);
        if (error.textContent !== message) error.textContent = message;
        error.hidden = !message;
        if (message) {
          input.setAttribute('aria-invalid', 'true');
          input.setAttribute('aria-describedby', error.id);
        } else {
          input.removeAttribute('aria-invalid');
          input.removeAttribute('aria-describedby');
        }
      });
    }

    function syncCompletedStart(teams, qty) {
      const input = document.getElementById('itemCompletedStart');
      const installed = Number(document.getElementById('itemInstalled').value);
      const visible = !itemForm.dataset.defaultStart && !document.getElementById('itemId').value
        && teams.length === 0 && Number(qty) > 0 && installed >= Number(qty);
      input.disabled = !visible;
      input.required = visible;
      document.getElementById('itemCompletedStartField').hidden = !visible;
      return visible ? input.value : '';
    }

    let previewTimer;
    function schedulePreview() {
      if (!itemForm || !planning) return;
      const seq = ++previewSeq;
      clearTimeout(previewTimer);
      renderConflicts([]);
      renderCapacityNote(0, '');
      const typeSel = document.getElementById('itemTypeId');
      const uom = selectedUom();
      const qty = document.getElementById('itemQty').value;
      const teams = currentTeams();
      const completedStart = syncCompletedStart(teams, qty);
      const remaining = document.getElementById('itemRemaining');
      remaining.value = '';
      document.getElementById('itemTeamCount').textContent = `${teams.length} tim dipilih`;
      if (!typeSel.value || Number(qty) <= 0) {
        renderPreview([['Status', 'Pilih jenis item dan isi target volume untuk melihat estimasi.']]);
        return;
      }
      const body = new URLSearchParams();
      body.set('csrf_token', planning.csrf || '');
      body.set('item_id', document.getElementById('itemId').value || '');
      body.set('scope_id', document.getElementById('itemScopeId').value || '0');
      body.set('type_id', typeSel.value);
      body.set('qty_target', qty);
      body.set('installed_to_date', document.getElementById('itemInstalled').value || '');
      body.set('schedule_by_team', '1');
      if (completedStart) body.set('completed_start', completedStart);
      teams.forEach((t) => {
        body.append('team_ids', t);
        teamRateRow(t)?.querySelectorAll('input:enabled').forEach((input) => {
          if (input.name) body.set(input.name, input.value);
        });
      });

      renderPreview([['Status', 'Menghitung estimasi…']]);
      previewTimer = setTimeout(() => fetch(planning.previewUrl, {
        method: 'POST',
        headers: { 'content-type': 'application/x-www-form-urlencoded' },
        body,
      })
        .then((r) => r.json())
        .then((data) => {
          if (seq !== previewSeq) return;
          if (!data.ok) {
            renderPreview([['Status', 'Estimasi belum tersedia. Periksa kembali isian formulir.']]);
            return;
          }
          const p = data.preview;
          const windowErrors = p.team_window_errors || {};
          renderTeamWindowErrors(windowErrors);
          renderConflicts(p.conflicts);
          renderCapacityNote(p.unallocated, uom);
          remaining.value = `${number.format(p.remaining / 1000)} ${uom}`.trim();
          if (Object.keys(windowErrors).length) {
            renderPreview([['Status', 'Periksa kembali tanggal penugasan tim.']]);
            return;
          }
          if (p.conflict_check === 'partial') {
            renderPreview([['Status', 'Lengkapi produksi semua tim. Peringatan sementara hanya untuk tim dengan isian lengkap.']]);
            return;
          }
          const formatDate = (iso) => iso
            ? new Date(`${iso}T00:00:00`).toLocaleDateString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' })
            : 'Belum dapat ditentukan';
          const scheduleReady = Boolean(p.remaining === 0 || (teams.length &&
            teams.every((t) => Number(body.get(`team_daily_plan_${t}`)) > 0)));
          const unavailable = p.conflict_check === 'unavailable';
          const durationsByTeam = new Map((p.team_durations || []).map((entry) => [String(entry.team_id), entry]));
          const teamDurations = teams.map((id) => durationsByTeam.get(id)).filter(Boolean);
          const teamDetails = document.createElement('ul');
          teamDetails.className = 'item-preview-team-list';
          for (const { team, days, window_start: start, window_end: end } of teamDurations) {
            const row = document.createElement('li');
            const scheduled = days > 0 ? `${number.format(days)} hari kerja terjadwal` : 'tidak dialokasikan';
            const assignment = start && end
              ? ` (${start === end ? formatDate(start) : `${formatDate(start)} – ${formatDate(end)}`})`
              : start ? ` (mulai ${formatDate(start)})` : end ? ` (hingga ${formatDate(end)})` : '';
            row.textContent = `${team}${assignment}: ${scheduled}`;
            teamDetails.append(row);
          }
          const scheduledDays = document.createDocumentFragment();
          scheduledDays.append(`${p.duration} hari`);
          if (p.calendar_holidays != null) {
            const note = document.createElement('small');
            note.className = 'item-preview-calendar-note';
            note.textContent = `Kalender Kerja: ${number.format(p.calendar_holidays)} hari libur ${p.end ? 'dalam rentang jadwal' : 'hingga alokasi terakhir'}.`;
            scheduledDays.append(note);
            const dates = p.calendar_holiday_dates || [];
            if (dates.length) {
              const list = document.createElement('ul');
              list.className = 'item-preview-team-list item-preview-holiday-list';
              for (const day of dates) {
                const row = document.createElement('li');
                row.textContent = formatDate(day);
                list.append(row);
              }
              const more = p.calendar_holidays - dates.length;
              if (more > 0) {
                const row = document.createElement('li');
                row.textContent = `${number.format(more)} tanggal lainnya`;
                list.append(row);
              }
              scheduledDays.append(list);
            }
          }
          renderPreview(!unavailable && (p.unallocated > 0 || (scheduleReady && p.end)) ? [
            ['Estimasi mulai–selesai', `${formatDate(p.start)} – ${formatDate(p.end)}`, 'item-preview-range'],
            ['Hari kerja terjadwal', scheduledDays, 'item-preview-days'],
            ...(teamDurations.length ? [['Durasi per tim', teamDetails, 'item-preview-teams']] : []),
            ['Kapasitas saat semua tim aktif', `${number.format(p.capacity / 1000)} ${uom}/hari`],
            ['Bobot Pekerjaan', `${percent.format(p.weight)}%`],
          ] : [['Status', unavailable ? 'Bentrok jadwal belum bisa diperiksa. Pekerjaan tetap bisa disimpan.' : 'Lengkapi tanggal mulai dan produksi tim jika masih ada sisa volume.']]);
        })
        .catch(() => {
          if (seq === previewSeq) renderPreview([['Status', 'Estimasi gagal dimuat. Ubah isian untuk mencoba lagi.']]);
        }), 200);
    }

    document.querySelectorAll('[data-open-item]').forEach((button) => {
      button.addEventListener('click', () => {
        if (!itemModal) return;
        clearErrors(itemForm);
        rejectedDates.clear();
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
          const savedTeams = item.teamIds.map(String);
          itemForm.querySelectorAll('input[name="team_ids"]').forEach((box) => {
            box.checked = savedTeams.includes(box.value);
          });
          savedTeams.forEach(appendTeamCard);
        } else {
          title.textContent = 'Tambah Pekerjaan';
          itemForm.action = itemForm.dataset.createUrl;
          itemForm.reset();
          document.getElementById('itemTypeId').selectedIndex = 0;
          document.getElementById('itemQty').value = '';
          itemForm.querySelectorAll('input[name="team_ids"]').forEach((box) => { box.checked = false; });
          document.getElementById('itemId').value = '';
          document.getElementById('itemScopeId').value = scopeId;
          document.getElementById('itemInstalled').value = '0';
        }
        const item = planning?.items[itemId];
        itemForm.querySelectorAll('input[name="team_ids"]').forEach((box) => {
          const row = teamRateRow(box.value);
          if (!row) return;
          const rate = box.checked && item ? (item.teamDaily?.[box.value] ?? item.daily) : 0;
          row.querySelector('input[type="number"]').value = rate > 0 ? rate / 1000 : '';
          const window = box.checked ? item?.teamWindows?.[box.value] : null;
          const start = row.querySelector('[data-team-start]');
          // Older assignments could start before the stored item floor, but never worked before it.
          start.value = box.checked && item
            ? (window?.start > item.start ? window.start : item.start) : '';
          start.defaultValue = start.value;
          row.querySelector('[data-team-end-field] input').value = window?.end || '';
          row.querySelector('[data-team-end-toggle]').checked = Boolean(window?.end);
        });
        syncTeamRates();
        schedulePreview();
        openDialog(itemModal);
      });
    });

    if (itemForm) {
      itemForm.addEventListener('submit', (event) => {
        const invalidDate = itemForm.querySelector('#itemCompletedStart:enabled:invalid, [data-team-end-field] input:enabled:invalid');
        if (!invalidDate) return;
        event.preventDefault();
        invalidDate.reportValidity();
      });
      document.getElementById('itemCompletedStart').addEventListener('change', schedulePreview);
      ['itemQty', 'itemInstalled'].forEach((id) => {
        document.getElementById(id).addEventListener('input', schedulePreview);
      });
      document.getElementById('itemTypeId').addEventListener('change', () => {
        refreshRateSummary();
        schedulePreview();
      });
      itemForm.querySelectorAll('input[name="team_ids"]').forEach((box) => {
        box.addEventListener('change', () => {
          if (box.checked) appendTeamCard(box.value);
          syncTeamRates();
          schedulePreview();
        });
      });
      itemForm.querySelectorAll('#itemTeamRates input[type="number"]').forEach((input) => {
        input.addEventListener('input', () => {
          refreshRateSummary();
          schedulePreview();
        });
      });
      itemForm.querySelectorAll('[data-team-end-toggle]').forEach((toggle) => {
        toggle.addEventListener('change', () => {
          if (!toggle.checked) {
            const end = toggle.closest('[data-team-rate]').querySelector('[data-team-end-field] input');
            rejectedDates.delete(end);
          }
          syncTeamRates();
          schedulePreview();
        });
      });
      itemForm.querySelectorAll('[data-team-window]').forEach((input) => {
        input.addEventListener('change', () => {
          rejectedDates.delete(input);
          schedulePreview();
        });
      });
      syncTeamRates();
      syncCompletedStart(currentTeams(), document.getElementById('itemQty').value);
    }

    // --- Konfirmasi hapus -------------------------------------------
    const confirmModal = document.getElementById('confirmModal');
    const confirmForm = document.getElementById('confirmForm');
    function confirmAction(title, body, label, url) {
      if (!confirmModal || !confirmForm) return;
      document.getElementById('confirmTitle').textContent = title;
      document.getElementById('confirmBody').textContent = body;
      const confirmBtn = document.getElementById('confirmBtn');
      confirmBtn.querySelector('[data-action-label]').textContent = label;
      confirmBtn.querySelector('use').setAttribute('href', label.startsWith('Hapus') ? '#i-trash' : '#i-check');
      confirmBtn.classList.toggle('btn-danger', label.startsWith('Hapus'));
      confirmBtn.classList.toggle('btn-primary', !label.startsWith('Hapus'));
      confirmForm.action = url;
      openDialog(confirmModal);
    }

    document.querySelectorAll('[data-delete-area]').forEach((button) => {
      button.addEventListener('click', () => {
        const id = button.dataset.areaId;
        confirmAction(
          'Hapus area fasilitas?',
          `Area "${button.dataset.areaName}" beserta cakupan dan item di dalamnya akan dihapus. Tindakan ini tidak dapat dibatalkan.`,
          'Hapus Area Fasilitas',
          replaceId(planning.areaDeleteBase, id),
        );
      });
    });

    document.querySelectorAll('[data-delete-scope]').forEach((button) => {
      button.addEventListener('click', () => {
        confirmAction(
          'Hapus cakupan?',
          `Cakupan "${button.dataset.scopeName}" beserta item pekerjaan di dalamnya akan dihapus. Tindakan ini tidak dapat dibatalkan.`,
          'Hapus Cakupan',
          replaceId(planning.scopeDeleteBase, button.dataset.scopeId),
        );
      });
    });

    document.querySelectorAll('[data-delete-item]').forEach((button) => {
      button.addEventListener('click', () => {
        confirmAction(
          'Hapus item pekerjaan?',
          `Item pekerjaan "${button.dataset.itemName}" akan dihapus dari cakupan ini. Tindakan ini tidak dapat dibatalkan.`,
          'Hapus Item',
          replaceId(planning.itemDeleteBase, button.dataset.itemId),
        );
      });
    });

    // --- Client-side search -------------------------------------------------
    const search = document.getElementById('planningSearch');
    if (search) {
      const cards = [...document.querySelectorAll('[data-planning-scope]')];
      const counts = document.getElementById('scopeCountBadge');
      const totals = counts.textContent.trim();
      const empty = document.getElementById('planningSearchEmpty');
      const applySearch = () => {
        const terms = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
        let visibleScopes = 0;
        let visibleItems = 0;
        cards.forEach((card) => {
          const scopeText = card.dataset.scopeSearch;
          const matchesScope = terms.every((term) => scopeText.includes(term));
          let anyItem = false;
          card.querySelectorAll('[data-item-row]').forEach((row) => {
            const match = terms.every((term) => `${scopeText} ${row.dataset.search}`.includes(term));
            row.hidden = !match;
            if (match) {
              anyItem = true;
              visibleItems++;
            }
          });
          card.hidden = !matchesScope && !anyItem;
          if (!card.hidden) visibleScopes++;
        });
        empty.hidden = visibleScopes > 0;
        counts.textContent = terms.length
          ? `${visibleScopes} dari ${cards.length} cakupan, ${visibleItems} item pekerjaan ditampilkan`
          : totals;
      };
      search.addEventListener('input', applySearch);
      if (search.value) applySearch();
    }

    // --- Reopen modal after server validation error -------------------------
    document.querySelectorAll('dialog[data-open]').forEach((dialog) => {
      openDialog(dialog);
      const firstError = dialog.querySelector('[aria-invalid="true"], .team-picker[aria-describedby~="itemTeamsErr"]');
      firstError?.focus();
      if (dialog === itemModal) {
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
