const dataNode = document.getElementById('catalogData');
const catalog = dataNode ? JSON.parse(dataNode.textContent) : null;

function openDialog(dialog) {
  if (!dialog) return;
  if (typeof dialog.showModal === 'function') {
    if (!dialog.open) dialog.showModal();
  } else {
    dialog.setAttribute('open', '');
  }
}

function closeDialog(dialog) {
  if (!dialog) return;
  if (typeof dialog.close === 'function') dialog.close();
  else dialog.removeAttribute('open');
}

document.querySelectorAll('[data-open-modal]').forEach((button) => {
  button.addEventListener('click', () => {
    const kind = button.dataset.openModal;
    if (kind === 'team') resetTeamModal();
    else resetTypeModal();
    openDialog(document.getElementById(kind === 'team' ? 'teamModal' : 'typeModal'));
  });
});

document.querySelectorAll('dialog[data-open]').forEach((dialog) => {
  openDialog(dialog);
});

function setPanel(name, moveFocus = false) {
  document.querySelectorAll('[data-panel-target]').forEach((button) => {
    const selected = button.dataset.panelTarget === name;
    button.setAttribute('aria-selected', String(selected));
    button.tabIndex = selected ? 0 : -1;
    if (selected && moveFocus) button.focus();
  });
  const teams = document.getElementById('catalogTeams');
  const types = document.getElementById('catalogTypes');
  if (teams) teams.hidden = name !== 'Teams';
  if (types) types.hidden = name !== 'Types';
  // keep the open tab in the URL so reload and back keep the same view
  const url = new URL(window.location.href);
  url.searchParams.set('panel', name);
  window.history.replaceState({}, '', url);
}

document.querySelectorAll('[data-panel-target]').forEach((button, index, buttons) => {
  button.addEventListener('click', () => setPanel(button.dataset.panelTarget));
  button.addEventListener('keydown', (event) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const nextIndex = event.key === 'Home'
      ? 0
      : event.key === 'End'
      ? buttons.length - 1
      : (index + (event.key === 'ArrowRight' ? 1 : -1) + buttons.length) % buttons.length;
    setPanel(buttons[nextIndex].dataset.panelTarget, true);
  });
});

function filterRows(containerId, emptyId, predicate, counterId, total, unit) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const rows = container.querySelectorAll('[data-catalog-row]');
  let visible = 0;
  rows.forEach((row) => {
    const show = predicate(row);
    row.hidden = !show;
    if (show) visible += 1;
  });
  const empty = document.getElementById(emptyId);
  if (empty) empty.hidden = !(rows.length > 0 && visible === 0);
  const counter = document.getElementById(counterId);
  if (counter) counter.textContent = `${visible} dari ${total} ${unit}`;
}

const teamSearch = document.getElementById('teamSearch');
const teamStatus = document.getElementById('teamStatus');
const typeSearch = document.getElementById('typeSearch');
const typeStatus = document.getElementById('typeStatus');

function applyTeamFilter() {
  if (!catalog) return;
  const query = (teamSearch?.value || '').trim().toLowerCase();
  const status = teamStatus?.value || '';
  filterRows(
    'teamGrid',
    'teamFilterEmpty',
    (card) =>
      (!status || card.dataset.status === status) &&
      (!query || card.dataset.search.includes(query)),
    'teamCount',
    catalog.teams.length,
    'tim',
  );
}

function applyTypeFilter() {
  if (!catalog) return;
  const query = (typeSearch?.value || '').trim().toLowerCase();
  const status = typeStatus?.value || '';
  filterRows(
    'typeGrid',
    'typeFilterEmpty',
    (card) =>
      (!status || card.dataset.status === status) &&
      (!query || card.dataset.search.includes(query)),
    'typeCount',
    catalog.typeCount,
    'jenis item',
  );
}

if (teamSearch) teamSearch.addEventListener('input', applyTeamFilter);
if (teamStatus) teamStatus.addEventListener('change', applyTeamFilter);
if (typeSearch) typeSearch.addEventListener('input', applyTypeFilter);
if (typeStatus) typeStatus.addEventListener('change', applyTypeFilter);

function closeMenus(except) {
  document.querySelectorAll('.kebab-menu').forEach((menu) => {
    if (menu === except) return;
    menu.hidden = true;
    menu.closest('.kebab-wrap')?.querySelector('.kebab')?.setAttribute('aria-expanded', 'false');
  });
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
    if (willOpen) menu.querySelector('.kebab-item')?.focus();
  });
});

document.addEventListener('click', () => closeMenus());
document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  const menu = event.target.closest('.kebab-menu');
  if (!menu || menu.hidden) return;
  menu.hidden = true;
  const trigger = menu.closest('.kebab-wrap')?.querySelector('.kebab');
  trigger?.setAttribute('aria-expanded', 'false');
  trigger?.focus();
});

function replaceId(base, id) {
  return base.replace(/\/0(\/|$)/, `/${id}$1`);
}

const teamModal = document.getElementById('teamModal');
const typeModal = document.getElementById('typeModal');
const deleteModal = document.getElementById('deleteModal');

function resetTeamModal() {
  if (!catalog || !teamModal) return;
  teamModal.querySelector('#teamTitle').textContent = 'Tambah Tim';
  const form = document.getElementById('teamForm');
  form.action = catalog.teamCreateUrl;
  form.reset();
  form.querySelectorAll('.field-error').forEach((node) => {
    node.hidden = true;
    node.textContent = '';
  });
  form.querySelectorAll('[aria-invalid]').forEach((node) => node.removeAttribute('aria-invalid'));
}

function resetTypeModal() {
  if (!catalog || !typeModal) return;
  typeModal.querySelector('#typeTitle').textContent = 'Tambah Jenis Item';
  const form = document.getElementById('typeForm');
  form.action = catalog.typeCreateUrl;
  form.reset();
  form.querySelectorAll('.field-error').forEach((node) => {
    node.hidden = true;
    node.textContent = '';
  });
  form.querySelectorAll('[aria-invalid]').forEach((node) => node.removeAttribute('aria-invalid'));
}

document.querySelectorAll('[data-edit-team]').forEach((button) => {
  button.addEventListener('click', () => {
    if (!catalog || !teamModal) return;
    const team = catalog.teams.find((row) => row.id === Number(button.dataset.editTeam));
    if (!team) return;
    closeMenus();
    teamModal.querySelector('#teamTitle').textContent = 'Edit Tim';
    const form = document.getElementById('teamForm');
    form.action = replaceId(catalog.teamUpdateBase, team.id);
    form.querySelector('#teamName').value = team.name;
    form.querySelector('#teamCode').value = team.code;
    form.querySelector('#teamHeadcount').value = team.headcount;
    form.querySelector('#teamPrimaryType').value = team.primaryTypeId ?? '';
    form.querySelector('#teamStatusInput').value = team.status;
    form.querySelectorAll('.field-error').forEach((node) => {
      node.hidden = true;
      node.textContent = '';
    });
    form.querySelectorAll('[aria-invalid]').forEach((node) => node.removeAttribute('aria-invalid'));
    openDialog(teamModal);
  });
});

document.querySelectorAll('[data-edit-type]').forEach((button) => {
  button.addEventListener('click', () => {
    if (!catalog || !typeModal) return;
    const item = catalog.types.find((row) => row.id === Number(button.dataset.editType));
    if (!item) return;
    closeMenus();
    typeModal.querySelector('#typeTitle').textContent = 'Edit Jenis Item';
    const form = document.getElementById('typeForm');
    form.action = replaceId(catalog.typeUpdateBase, item.id);
    form.querySelector('#typeName').value = item.name;
    form.querySelector('#typeUom').value = item.uom;
    form.querySelectorAll('.field-error').forEach((node) => {
      node.hidden = true;
      node.textContent = '';
    });
    form.querySelectorAll('[aria-invalid]').forEach((node) => node.removeAttribute('aria-invalid'));
    openDialog(typeModal);
  });
});

document.querySelectorAll('[data-delete-team]').forEach((button) => {
  button.addEventListener('click', () => {
    if (!catalog || !deleteModal) return;
    const team = catalog.teams.find((row) => row.id === Number(button.dataset.deleteTeam));
    if (!team) return;
    closeMenus();
    deleteModal.querySelector('#deleteTitle').textContent = 'Hapus tim';
    deleteModal.querySelector('#deleteBody').textContent = `Tim "${team.name}" akan dihapus dari katalog.`;
    document.getElementById('deleteForm').action = replaceId(catalog.teamDeleteBase, team.id);
    openDialog(deleteModal);
  });
});

document.querySelectorAll('[data-delete-type]').forEach((button) => {
  button.addEventListener('click', () => {
    if (!catalog || !deleteModal) return;
    const item = catalog.types.find((row) => row.id === Number(button.dataset.deleteType));
    if (!item) return;
    closeMenus();
    deleteModal.querySelector('#deleteTitle').textContent = 'Hapus jenis item';
    deleteModal.querySelector('#deleteBody').textContent = `Jenis item "${item.name}" akan dihapus dari katalog.`;
    document.getElementById('deleteForm').action = replaceId(catalog.typeDeleteBase, item.id);
    openDialog(deleteModal);
  });
});
