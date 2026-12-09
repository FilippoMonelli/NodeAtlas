// Helpers shared by the scripts of the server pages (user-menu.js, board-list.js). A classic script, loaded before them.
window.nodeatlasPage = {
  /** POSTs a form with fetch: the server answers 204 instead of redirecting. `fields` replace the form's values. */
  post(form, fields = {}) {
    const body = new FormData(form);
    for (const [key, value] of Object.entries(fields)) body.set(key, value);
    return fetch(form.action, {
      method: 'POST',
      body,
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'fetch' },
    }).then((response) => {
      if (!response.ok) throw new Error(String(response.status));
    });
  },

  /** Closes an open <details> on a click outside it or on Escape; `onEscape` runs after an Escape. */
  autoClose(details, onEscape) {
    document.addEventListener('click', (event) => {
      if (details.open && !details.contains(/** @type {Node} */ (event.target))) details.open = false;
    });
    document.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape' || !details.open) return;
      details.open = false;
      if (onEscape) onEscape();
    });
  },
};
