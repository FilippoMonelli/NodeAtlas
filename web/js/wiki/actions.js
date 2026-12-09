// Small behaviours of the documentation and password pages, driven by data attributes (no inline handlers,
// so the pages keep a strict Content-Security-Policy):
//   form[data-confirm]       asks before submitting
//   select[data-autosubmit]  submits its form when changed
//   [data-print]             prints the page

export function initPageActions(root = document) {
  root.querySelectorAll('form[data-confirm]').forEach((/** @type {HTMLFormElement} */ form) => {
    form.addEventListener('submit', (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });
  root.querySelectorAll('select[data-autosubmit]').forEach((/** @type {HTMLSelectElement} */ select) => {
    select.addEventListener('change', () => select.form.submit());
  });
  root.querySelectorAll('[data-print]').forEach((button) => {
    button.addEventListener('click', () => window.print());
  });
}
