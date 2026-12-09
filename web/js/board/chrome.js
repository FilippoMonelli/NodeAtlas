// Panels drawn over the board: the add-node palette and the drawing title block.

import { KINDS, TYPES, typesOfKind } from '../config.js';
import { h } from '../dom.js';
import { typeIcon } from '../icons.js';
import { t, locale } from '../i18n.js';

export function renderPalette(container, onAdd, kind = 'backup', onAddZone = null) {
  container.replaceChildren(
    h('span', { class: 'pal-title' }, t('Aggiungi')),
    ...typesOfKind(kind).map((type) =>
      h(
        'button',
        { type: 'button', class: `pal-btn ty-${type}`, onclick: () => onAdd(type) },
        h('span', { class: 'ico', html: typeIcon(type) }),
        h('span', null, TYPES[type].label),
      ),
    ),
    ...(onAddZone
      ? [
          h(
            'button',
            {
              type: 'button',
              class: 'pal-btn pal-zone',
              title: t('Rettangolo che raggruppa i nodi (sede, rack, comune…)'),
              onclick: onAddZone,
            },
            h('span', { class: 'ico zone-ico' }),
            h('span', null, t('Zona')),
          ),
        ]
      : []),
  );
}

/** Small "title block" in the corner, like on a technical drawing. */
export function renderTitleBlock(container, board) {
  let updated = '';
  try {
    updated = new Date(board.updated).toLocaleString(locale(), { dateStyle: 'short', timeStyle: 'short' });
  } catch {
    updated = '';
  }
  container.replaceChildren(
    h('div', { class: 'tb-name' }, board.name || KINDS[board.kind].defaultName),
    h(
      'div',
      { class: 'tb-meta' },
      t('{nodes} nodi · {edges} collegamenti', { nodes: board.nodes.length, edges: board.edges.length }),
    ),
    h('div', { class: 'tb-meta' }, t('Agg. {date}', { date: updated })),
    h(
      'ul',
      { class: 'tb-leg' },
      typesOfKind(board.kind).map((type) =>
        h('li', { class: `ty-${type}` }, h('span', { class: 'sw' }), TYPES[type].label),
      ),
    ),
    ...(board.kind === 'backup' ? [h('div', { class: 'tb-note' }, t('Tratteggio = fuori sede'))] : []),
  );
}
