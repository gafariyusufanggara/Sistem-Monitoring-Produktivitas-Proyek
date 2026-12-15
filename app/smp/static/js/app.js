document.documentElement.classList.add('js');

const sidebar = document.getElementById('appSidebar');
const opener = document.querySelector('[data-action="toggle-sidebar"]');
const backdrop = document.querySelector('[data-action="close-sidebar"]');

function setSidebar(open) {
  if (!sidebar) return;
  sidebar.classList.toggle('is-open', open);
  if (opener) opener.setAttribute('aria-expanded', String(open));
}

if (opener) opener.addEventListener('click', () => setSidebar(true));
if (backdrop) backdrop.addEventListener('click', () => setSidebar(false));
if (sidebar) {
  sidebar.querySelectorAll('[data-action="close-sidebar"]').forEach((button) => {
    button.addEventListener('click', () => setSidebar(false));
  });
}
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') setSidebar(false);
});

// Menu akun di top bar: satu tombol pemicu, tutup lewat Escape atau klik di luar.
const account = document.querySelector('.topbar-account');
if (account) {
  const accountTrigger = account.querySelector('.topbar-user');
  const accountMenu = account.querySelector('.account-menu');
  const closeAccount = (refocus) => {
    if (accountMenu.hidden) return;
    accountMenu.hidden = true;
    accountTrigger.setAttribute('aria-expanded', 'false');
    if (refocus) accountTrigger.focus();
  };
  accountTrigger.addEventListener('click', (event) => {
    const open = accountMenu.hidden;
    accountMenu.hidden = !open;
    accountTrigger.setAttribute('aria-expanded', String(open));
    // Mouse click tidak memindahkan fokus; pembuka lewat keyboard langsung ke aksi.
    if (open && event.detail === 0) accountMenu.querySelector('.account-item')?.focus();
  });
  document.addEventListener('click', (event) => {
    if (!account.contains(event.target)) closeAccount(false);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeAccount(true);
  });
}

document.querySelectorAll('#toastStack .toast').forEach((toast) => {
  window.setTimeout(() => {
    toast.style.opacity = '0';
    window.setTimeout(() => toast.remove(), 250);
  }, 4000);
});

// Tandai form POST yang sedang dikirim supaya pengguna melihat prosesnya dan
// klik ganda tidak mengirim data dua kali.
document.addEventListener('submit', (event) => {
  const form = event.target;
  if (!(form instanceof HTMLFormElement) || form.method !== 'post') return;
  if (form.dataset.submitting) {
    event.preventDefault();
    return;
  }
  form.dataset.submitting = 'true';
  form.setAttribute('aria-busy', 'true');
  document.body.setAttribute('aria-busy', 'true');
  const button = event.submitter;
  if (button) {
    button.classList.add('is-loading');
    button.setAttribute('aria-busy', 'true');
    button.disabled = true;
  }
});

// Browser bisa memulihkan halaman dari cache (tombol kembali) dalam keadaan
// sibuk; bersihkan supaya form bisa dipakai lagi.
window.addEventListener('pageshow', () => {
  document.body.removeAttribute('aria-busy');
  document.querySelectorAll('.is-loading').forEach((node) => {
    node.classList.remove('is-loading');
    node.removeAttribute('aria-busy');
    if (node instanceof HTMLButtonElement) node.disabled = false;
  });
  document.querySelectorAll('form[data-submitting]').forEach((form) => {
    delete form.dataset.submitting;
    form.removeAttribute('aria-busy');
  });
});
