// Kalender kerja: modal hari libur/Sabtu dan ganti tahun tanpa reload.
// Dipanggil ulang setelah bagian halaman ditukar (ganti tahun).
function initCalendar() {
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

  function clearHolidayErrors() {
    if (!holidayForm) return;
    holidayForm.querySelectorAll('.field-error').forEach((node) => {
      node.hidden = true;
      node.textContent = '';
    });
    holidayForm.querySelectorAll('[aria-invalid]').forEach((node) => {
      node.removeAttribute('aria-invalid');
      node.removeAttribute('aria-describedby');
    });
  }

  function openHoliday(
    date = '',
    description = '',
    updateUrl = '',
    deleteUrl = '',
    dateText = '',
  ) {
    if (!holidayModal || !holidayForm) return;
    clearHolidayErrors();
    const year = holidayForm.querySelector('input[name="year"]')?.value;
    holidayForm.action = updateUrl || holidayForm.dataset.createUrl;
    holidayTitle.textContent = updateUrl ? 'Edit Hari Libur' : 'Tambah Hari Libur';
    holidayDate.value = date || (year ? `${year}-01-01` : '');
    holidayDesc.value = description || '';
    deleteHolidayBtn.hidden = !deleteUrl;
    deleteHolidayBtn.dataset.deleteUrl = deleteUrl;
    deleteHolidayBtn.dataset.dateText = dateText || date;
    openDialog(holidayModal);
    holidayDate.focus();
  }

  if (holidayForm && !holidayForm.dataset.createUrl) holidayForm.dataset.createUrl = holidayForm.action;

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

  function confirmAction(title, body, label, url) {
    if (!confirmModal || !confirmForm) return;
    confirmTitle.textContent = title;
    confirmBody.textContent = body;
    confirmButton.textContent = label;
    confirmForm.action = url;
    openDialog(confirmModal);
  }

  document.querySelectorAll('[data-action="saturday"]').forEach((button) => {
    button.addEventListener('click', () => {
      const isOff = button.dataset.off === '1';
      confirmAction(
        isOff ? 'Jadikan Sabtu hari kerja?' : 'Jadikan Sabtu hari libur?',
        `${button.dataset.dateText} ${isOff ? 'akan kembali dihitung' : 'tidak akan dihitung'} sebagai hari kerja efektif. Jadwal proyek dihitung ulang.`,
        isOff ? 'Jadikan Hari Kerja' : 'Jadikan Hari Libur',
        button.dataset.saturdayUrl,
      );
    });
  });

  if (deleteHolidayBtn) {
    deleteHolidayBtn.addEventListener('click', () => {
      if (!deleteHolidayBtn.dataset.deleteUrl) return;
      closeDialog(holidayModal);
      confirmAction(
        'Hapus hari libur?',
        `Hari libur ${deleteHolidayBtn.dataset.dateText || holidayDate.value} akan dihapus. Jadwal kembali mengikuti aturan hari tersebut.`,
        'Hapus Hari Libur',
        deleteHolidayBtn.dataset.deleteUrl,
      );
    });
  }

  document.querySelectorAll('dialog[data-open]').forEach((dialog) => {
    openDialog(dialog);
    dialog.querySelector('input:not([type="hidden"])')?.focus();
  });
}

initCalendar();
viewSwapper('main', { onSwap: initCalendar });