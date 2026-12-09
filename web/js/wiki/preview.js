// Live preview of the documentation editor: the server turns the Markdown into safe HTML (wiki/markup.py).

import { h } from '../dom.js';

const DELAY_MS = 400;

/**
 * Keeps `preview` in step with `input`, unless `panes` shows the text box alone.
 * Returns refresh(), to update it now (e.g. when the preview is shown again).
 */
export function startPreview({ form, input, preview, panes, msg, csrf }) {
  let timer = null;
  let shown = null;
  let pending = 0;

  async function refresh() {
    if (panes.dataset.mode === 'write' || input.value === shown) return;
    const text = input.value;
    const ticket = ++pending;
    const body = new FormData();
    body.set('body', text);
    if (form.dataset.page) body.set('page', form.dataset.page);
    try {
      const response = await fetch(form.dataset.previewUrl, {
        method: 'POST',
        body,
        credentials: 'same-origin',
        headers: { 'X-CSRFToken': csrf(), 'X-Requested-With': 'fetch' },
      });
      if (!response.ok) throw new Error(String(response.status));
      const { html } = await response.json();
      if (ticket !== pending) return; // an older answer arriving late
      preview.innerHTML = html; // already cleaned by the server
      shown = text;
    } catch {
      if (ticket === pending) preview.replaceChildren(h('p', { class: 'muted' }, msg('PreviewError')));
    }
  }

  input.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(refresh, DELAY_MS);
  });
  refresh();
  return refresh;
}
