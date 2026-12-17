// Kalender kerja: modal hari libur/Sabtu dan ganti tahun tanpa reload.
// Dipanggil ulang setelah bagian halaman ditukar (ganti tahun).
function initCalendar() {
  const yearSelect = document.querySelector('[data-year-select]');
  if (yearSelect) {
    // DOMParser dapat memuat isi noscript saat kalender ditukar.
    yearSelect.form.querySelector('noscript')?.remove();
    yearSelect.addEventListener('change', () => yearSelect.form.requestSubmit());
  }

  function openDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
    }
  }

  const holidayModal = document.getElementById('holidayModal');
  const holidayForm = document.getElementById('holidayForm');
  const holidayTitle = document.getElementById('holidayModalTitle');
  const holidayDate = document.getElementById('holidayDate');
  const holidayDesc = document.getElementById('holidayDesc');
  const deleteHolidayBtn = document.getElementById('deleteHolidayBtn');
  const confirmModal = document.getElementById('calendarConfirmModal');
  const confirmTitle = document.getElementById('calendarConfirmTitle');
  const confirmBody = document.getElementById('calendarConfirmBody');
  const confirmForm = document.getElementById('calendarConfirmForm');
  const confirmButton = document.getElementById('calendarConfirmBtn');

  function clearFieldError(input) {
    const error = document.getElementById(`${input.id}Err`);
    error.hidden = true;
    error.textContent = '';
    input.removeAttribute('aria-invalid');
    input.removeAttribute('aria-describedby');
  }

  [holidayDate, holidayDesc].filter(Boolean).forEach((input) => {
    input.addEventListener('input', () => clearFieldError(input));
  });

  function openHoliday(
    date = '',
    description = '',
    updateUrl = '',
    deleteUrl = '',
    dateText = '',
  ) {
    if (!holidayModal || !holidayForm) return;
    clearFieldError(holidayDate);
    clearFieldError(holidayDesc);
    holidayForm.action = updateUrl || holidayForm.dataset.createUrl;
    holidayTitle.textContent = updateUrl ? 'Edit Hari Libur' : 'Tambah Hari Libur';
    holidayDate.value = date;
    holidayDesc.value = description || '';
    deleteHolidayBtn.hidden = !deleteUrl;
    deleteHolidayBtn.dataset.deleteUrl = deleteUrl;
    deleteHolidayBtn.dataset.dateText = dateText || date;
    openDialog(holidayModal);
    (updateUrl ? holidayDesc : holidayDate).focus();
  }

  document.querySelectorAll('[data-open-holiday]').forEach((button) => {
    button.addEventListener('click', () => openHoliday());
  });

  document.querySelectorAll('[data-action="holiday"]').forEach((button) => {
    button.addEventListener('click', () => {
      openHoliday(
        button.dataset.date,
        button.dataset.description,
        button.dataset.holidayUrl,
        button.dataset.deleteUrl,
        button.dataset.dateText,
      );
    });
  });

  function confirmAction({ title, body, label, url, off, destructive = false }) {
    if (!confirmModal || !confirmForm) return;
    confirmTitle.textContent = title;
    confirmBody.textContent = body;
    confirmButton.querySelector('[data-action-label]').textContent = label;
    confirmButton.querySelector('use').setAttribute('href', destructive ? '#i-trash' : '#i-check');
    confirmButton.classList.toggle('btn-danger', destructive);
    confirmButton.classList.toggle('btn-primary', !destructive);
    confirmForm.action = url;
    const offInput = confirmForm.elements.namedItem('off');
    offInput.disabled = off === undefined;
    offInput.value = off ? '1' : '0';
    openDialog(confirmModal);
  }

  document.querySelectorAll('[data-action="saturday"]').forEach((button) => {
    button.addEventListener('click', () => {
      const isOff = button.dataset.off === '1';
      confirmAction({
        title: isOff ? 'Jadikan Sabtu hari kerja?' : 'Jadikan Sabtu hari libur?',
        body: `${button.dataset.dateText} akan menjadi ${isOff ? 'hari kerja' : 'hari libur'}. Jadwal proyek akan dihitung ulang.`,
        label: isOff ? 'Jadikan Hari Kerja' : 'Jadikan Hari Libur',
        url: button.dataset.saturdayUrl,
        off: !isOff,
      });
    });
  });

  document.querySelectorAll('#deleteHolidayBtn, [data-holiday-list-delete]').forEach((button) => {
    button.addEventListener('click', () => {
      const { deleteUrl, dateText, description } = button.dataset;
      if (!deleteUrl) return;
      const holiday = description ? `${description} (${dateText})` : `Hari libur pada ${dateText}`;
      confirmAction({
        title: 'Hapus hari libur?',
        body: `${holiday} akan dihapus. Jadwal proyek akan dihitung ulang.`,
        label: 'Hapus Hari Libur',
        url: deleteUrl,
        destructive: true,
      });
    });
  });

  if (holidayModal?.hasAttribute('data-open')) {
    const original = holidayModal.dataset.originalDate;
    const trigger = [...document.querySelectorAll('[data-action=holiday]')]
      .find((button) => button.dataset.date === original) || document.getElementById('addHolidayBtn');
    holidayModal.addEventListener('close', () => trigger?.focus(), { once: true });
    openDialog(holidayModal);
    (holidayForm.querySelector('[aria-invalid="true"]') || holidayDate).focus();
  }
}

initCalendar();
const calendarStatus = document.createElement('p');
calendarStatus.className = 'sr-only';
calendarStatus.setAttribute('role', 'status');
document.body.append(calendarStatus);
viewSwapper('main', {
  onSwap(root) {
    initCalendar();
    const year = root.querySelector('[data-calendar-year]')?.dataset.calendarYear;
    if (year) calendarStatus.textContent = `Kalender ${year} ditampilkan.`;
  },
});
