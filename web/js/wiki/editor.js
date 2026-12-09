// The documentation page editor (wiki/templates/wiki/edit.html): Markdown toolbar and shortcuts, the three views,
// live preview, link suggestions, attachments, and a question before leaving with unsaved changes.
// The texts come translated from the page (data-msg-* on the form).

import { createLinkSuggest } from './link-suggest.js';
import { markdownEditing } from './markdown.js';
import { startPreview } from './preview.js';
import { enableUploads } from './uploads.js';

export function initEditor(form) {
  const input = form.querySelector('.md-input');
  const panes = form.querySelector('.editor-panes');
  const toolbar = form.querySelector('.md-toolbar');
  /** A text of the page: data-msg-<key>, with {name} placeholders. */
  const msg = (key, params = {}) =>
    (form.dataset[`msg${key}`] || '').replace(/\{(\w+)\}/g, (m, k) => (k in params ? params[k] : m));
  const csrf = () => (form.querySelector('input[name=csrfmiddlewaretoken]') || {}).value || '';
  toolbar.hidden = false;

  guardUnsavedChanges(form, input);

  const md = markdownEditing(input);
  const suggest = createLinkSuggest({ form, input, msg });
  const word = msg('Text') || 'text';
  const column = msg('Column') || 'Column';
  const actions = {
    h2: () => md.linePrefix('## '),
    h3: () => md.linePrefix('### '),
    bold: () => md.wrap('**', '**', word),
    italic: () => md.wrap('*', '*', word),
    code: () => md.wrap('`', '`', word),
    codeblock: () => md.wrap('\n```\n', '\n```\n', word),
    ul: () => md.linePrefix('- '),
    ol: () => md.linePrefix((i) => `${i + 1}. `),
    note: () => md.block(`!!! warning "${msg('Warning') || 'Warning'}"\n    ${word}`),
    table: () => md.block(`| ${column} 1 | ${column} 2 |\n|---|---|\n|  |  |`),
    link: () => md.wrap('[[', ']]', msg('PageTitle') || 'Page'),
    board: () => {
      md.wrap('[[board:', ']]');
      suggest.update();
    },
  };
  toolbar.querySelectorAll('[data-md]').forEach((button) => {
    button.addEventListener('click', () => actions[button.dataset.md]());
  });

  input.addEventListener('keydown', (event) => {
    if (!(event.ctrlKey || event.metaKey)) return;
    const key = event.key.toLowerCase();
    if (key === 's')
      form.querySelector('button[value=continue]').click(); // save and continue
    else if (key === 'b') actions.bold();
    else if (key === 'i') actions.italic();
    else return;
    event.preventDefault();
  });

  const refresh = startPreview({ form, input, preview: form.querySelector('.md-preview'), panes, msg, csrf });

  // views: write / side by side / preview
  const views = toolbar.querySelectorAll('[data-view]');
  function setView(mode) {
    panes.dataset.mode = mode;
    views.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === mode)));
    if (mode !== 'write') refresh();
  }
  views.forEach((b) => b.addEventListener('click', () => setView(b.dataset.view)));
  if (window.matchMedia('(max-width: 900px)').matches) setView('write');

  enableUploads({
    form,
    input,
    toolbar,
    status: form.querySelector('.upload-status'),
    msg,
    csrf,
    insert: md.block,
  });
}

/** Unsaved changes: the browser asks before leaving the page, not when saving. */
function guardUnsavedChanges(form, input) {
  let dirty = false;
  let submitting = false;
  const touched = () => {
    dirty = true;
  };
  input.addEventListener('input', touched);
  form
    .querySelectorAll('input[name=title], select[name=parent]')
    .forEach((el) => el.addEventListener('input', touched));
  form.addEventListener('submit', () => {
    submitting = true;
  });
  window.addEventListener('beforeunload', (event) => {
    if (dirty && !submitting) event.preventDefault();
  });
}
