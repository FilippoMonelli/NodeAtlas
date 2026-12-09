// Search box over the board: type a name, an IP or a location, pick a node, the board centres on it.

import { TYPES } from '../config.js';
import { h } from '../dom.js';
import { searchNodes } from '../search.js';
import { t } from '../i18n.js';

export function createSearch({ container, store, focusNode }) {
  const results = h('ul', { class: 'search-results', role: 'listbox', hidden: true });
  const input = h('input', {
    type: 'search',
    class: 'search-input',
    placeholder: t('Cerca nodo ( / )'),
    'aria-label': t('Cerca un nodo'),
    autocomplete: 'off',
    spellcheck: 'false',
  });
  let hits = [];
  let active = 0;

  function pick(node) {
    store.select({ kind: 'node', id: node.id });
    focusNode(node.id);
    input.value = '';
    close();
    input.blur();
  }

  function close() {
    results.hidden = true;
    results.replaceChildren();
  }

  function draw() {
    results.replaceChildren(
      ...hits.map((node, i) =>
        h(
          'li',
          {
            role: 'option',
            class: `search-hit${i === active ? ' on' : ''}`,
            'aria-selected': String(i === active),
            onmousedown: (event) => {
              event.preventDefault();
              pick(node);
            },
          },
          h('strong', null, node.name || TYPES[node.type].label),
          h('span', null, `${TYPES[node.type].label}${(node.fields || {}).ip ? ` · ${node.fields.ip}` : ''}`),
        ),
      ),
    );
    results.hidden = false;
    if (!hits.length) results.replaceChildren(h('li', { class: 'search-none' }, t('Nessun nodo trovato')));
  }

  input.addEventListener('input', () => {
    hits = searchNodes(store.state, input.value);
    active = 0;
    if (!input.value.trim()) close();
    else draw();
  });
  input.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown' && hits.length) {
      event.preventDefault();
      active = (active + 1) % hits.length;
      draw();
    } else if (event.key === 'ArrowUp' && hits.length) {
      event.preventDefault();
      active = (active - 1 + hits.length) % hits.length;
      draw();
    } else if (event.key === 'Enter' && hits[active]) {
      event.preventDefault();
      pick(hits[active]);
    } else if (event.key === 'Escape') {
      input.value = '';
      close();
      input.blur();
    }
  });
  input.addEventListener('blur', () => setTimeout(close, 120));

  container.replaceChildren(input, results);
  return {
    focus: () => {
      input.focus();
      input.select();
    },
  };
}
