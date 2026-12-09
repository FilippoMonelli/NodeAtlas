// User menu in the top bar (server pages and editor). Without JavaScript it still works:
// <details> opens and closes, and the theme buttons post a normal form.
// With JavaScript: it closes on outside click or Escape, and the theme changes without reloading
// (important in the editor, where a reload could interrupt a pending save).
(function () {
  const menu = document.getElementById('userMenu');
  if (!(menu instanceof HTMLDetailsElement)) return;

  const page = window.nodeatlasPage;
  page.autoClose(menu, () => menu.querySelector('summary').focus());

  function applyTheme(value) {
    const root = document.documentElement;
    if (value) root.dataset.theme = value;
    else delete root.dataset.theme;
    /** @type {NodeListOf<HTMLButtonElement>} */
    const buttons = document.querySelectorAll('[data-theme-switch] button');
    for (const button of buttons) {
      button.setAttribute('aria-pressed', String(button.value === value));
    }
  }

  /** @type {NodeListOf<HTMLFormElement>} */
  const forms = document.querySelectorAll('[data-theme-switch]');
  for (const form of forms) {
    form.addEventListener('submit', async (event) => {
      const button = /** @type {HTMLButtonElement | null} */ (event.submitter);
      if (!button || !window.fetch) return; // fall back to the normal form post
      event.preventDefault();
      const previous = document.documentElement.dataset.theme || '';
      applyTheme(button.value);
      try {
        await page.post(form, { theme: button.value });
      } catch {
        applyTheme(previous);
      }
    });
  }
})();
