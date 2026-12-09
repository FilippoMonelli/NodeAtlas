// Form building blocks shared by the inspector panels.

import { TYPES } from '../config.js';
import { h } from '../dom.js';
import { iconButton } from '../icons.js';
import { t } from '../i18n.js';

export function field(label, control) {
  return h('label', { class: 'fld' }, h('span', { class: 'lbl' }, label), control);
}

/** Text input that reports every change through `onChange(value)`. */
export function textInput(value, placeholder, onChange, extra = {}) {
  return h('input', {
    type: 'text',
    value: value || '',
    placeholder: placeholder || '',
    autocomplete: 'off',
    oninput: (event) => onChange(event.target.value),
    ...extra,
  });
}

/** options: strings, or [value, label] pairs. An empty string is shown as a dash. */
export function selectInput(options, value, onChange) {
  return h(
    'select',
    { onchange: (event) => onChange(event.target.value), value: value || '' },
    options.map((option) => {
      const [optValue, label] = Array.isArray(option) ? option : [option, option || '—'];
      return h('option', { value: optValue }, label);
    }),
  );
}

export function section(title, ...children) {
  return h('section', { class: 'sec' }, title ? h('h3', null, title) : null, ...children);
}

/** Close button for the bottom sheet shown on phones. */
export function closeButton(store) {
  return iconButton('x', t('Chiudi pannello'), () => store.select(null), 'sheet-close');
}

/** Button that selects another node when clicked. */
export function nodeLink(node, store) {
  return h(
    'button',
    {
      type: 'button',
      class: `lk-name ty-${node.type}`,
      onclick: () => store.select({ kind: 'node', id: node.id }),
    },
    h('span', { class: 'dot' }),
    h('span', null, node.name || TYPES[node.type].label),
  );
}

/** Delete button that needs a second click to confirm (confirm() is not available to every page). */
export function confirmDeleteButton(label, onConfirm) {
  const button = h(
    'button',
    {
      type: 'button',
      class: 'btn danger',
      onclick: () => {
        if (button.classList.contains('armed')) {
          onConfirm();
          return;
        }
        button.classList.add('armed');
        button.textContent = t('Conferma eliminazione');
        setTimeout(() => {
          if (button.isConnected) {
            button.classList.remove('armed');
            button.textContent = label;
          }
        }, 3500);
      },
    },
    label,
  );
  return button;
}

/**
 * A button that loads boards and then lets the user choose one: { start, picker } to append.
 * `load()` returns the boards ({ id, name, owner }), `empty` is the text when there are none,
 * `onPick(board, picker)` gets the chosen one (and the picker area, to show what comes next).
 */
export function boardPicker({ label, load, empty, onPick }) {
  const hint = (text) => h('p', { class: 'hint' }, text);
  const picker = h('div', { class: 'ref-picker' });
  const start = h(
    'button',
    {
      type: 'button',
      class: 'btn',
      onclick: async () => {
        start.disabled = true;
        picker.replaceChildren(hint(t('Carico le lavagne…')));
        let boards;
        try {
          boards = await load();
        } catch {
          picker.replaceChildren(hint(t('Impossibile caricare l’elenco delle lavagne.')));
          return;
        }
        if (!boards.length) {
          picker.replaceChildren(hint(empty));
          return;
        }
        picker.replaceChildren(
          selectInput(
            [['', t('Scegli la lavagna…')], ...boards.map((b) => [b.id, `${b.name} (${b.owner})`])],
            '',
            (value) => {
              const chosen = boards.find((b) => b.id === value);
              if (chosen) onPick(chosen, picker);
            },
          ),
        );
      },
    },
    label,
  );
  return { start, picker };
}
