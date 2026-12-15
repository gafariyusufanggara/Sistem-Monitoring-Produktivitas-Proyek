// Dialog konfirmasi restore: pilih berkas, wajib ketik kata konfirmasi.
const dialog = document.getElementById('restoreDialog');

if (dialog) {
  const nameInput = document.getElementById('restoreName');
  const fileLabel = document.getElementById('restoreFile');
  const confirmInput = document.getElementById('restoreConfirm');
  const form = document.getElementById('restoreForm');
  const word = 'PULIHKAN';

  document.querySelectorAll('[data-restore-name]').forEach((button) => {
    button.addEventListener('click', () => {
      const name = button.dataset.restoreName || '';
      nameInput.value = name;
      fileLabel.textContent = name;
      confirmInput.value = '';
      confirmInput.setCustomValidity('');
      dialog.showModal();
      confirmInput.focus();
    });
  });

  dialog.querySelector('[data-close-dialog]')?.addEventListener('click', () => {
    dialog.close();
  });

  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) dialog.close();
  });

  confirmInput.addEventListener('input', () => {
    confirmInput.setCustomValidity('');
  });

  form.addEventListener('submit', (event) => {
    if (confirmInput.value.trim().toUpperCase() !== word) {
      event.preventDefault();
      confirmInput.setCustomValidity(`Ketik ${word} untuk melanjutkan.`);
      confirmInput.reportValidity();
    }
  });
}
