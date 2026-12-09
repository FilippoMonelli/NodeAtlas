// Inspector panel for several selected nodes: align, distribute, copy, delete.

import { TYPES } from '../config.js';
import { h } from '../dom.js';
import { closeButton, confirmDeleteButton, nodeLink, section } from './widgets.js';
import { t } from '../i18n.js';

const ALIGN = [
  ['left', t('Sinistra'), t('Allinea i bordi sinistri')],
  ['hcenter', t('Centro'), t('Allinea i centri in orizzontale')],
  ['right', t('Destra'), t('Allinea i bordi destri')],
  ['top', t('Alto'), t('Allinea i bordi superiori')],
  ['vcenter', t('Medio'), t('Allinea i centri in verticale')],
  ['bottom', t('Basso'), t('Allinea i bordi inferiori')],
];

export function renderMultiInspector(el, ids, ctx) {
  const { store } = ctx;
  const nodes = ids.map((id) => store.node(id)).filter(Boolean);
  const button = (label, title, onclick, disabled = false) =>
    h('button', { type: 'button', class: 'btn small', title, disabled, onclick }, label);

  el.append(
    h(
      'div',
      { class: 'insp-head' },
      h(
        'div',
        { class: 'insp-title' },
        h('span', { class: 'kicker' }, t('Selezione')),
        h('strong', null, t('{n} nodi selezionati', { n: nodes.length })),
      ),
      closeButton(store),
    ),
    section(
      t('Allinea'),
      h(
        'div',
        { class: 'btn-grid' },
        ALIGN.map(([mode, label, title]) => button(label, title, () => store.alignSelection(mode))),
      ),
    ),
    section(
      t('Distribuisci'),
      h(
        'div',
        { class: 'btn-grid two' },
        button(
          t('Orizzontalmente'),
          t('Stessa distanza tra i nodi, da sinistra a destra'),
          () => store.distributeSelection('x'),
          nodes.length < 3,
        ),
        button(
          t('Verticalmente'),
          t('Stessa distanza tra i nodi, dall’alto al basso'),
          () => store.distributeSelection('y'),
          nodes.length < 3,
        ),
      ),
      nodes.length < 3 ? h('p', { class: 'hint' }, t('Servono almeno tre nodi.')) : null,
    ),
    section(
      t('Nodi'),
      ...nodes.map((n) =>
        h('div', { class: 'lk' }, nodeLink(n, store), h('span', { class: 'muted' }, TYPES[n.type].label)),
      ),
    ),
    h(
      'div',
      { class: 'actions' },
      button(t('Duplica'), t('Copia e incolla con un piccolo spostamento (Ctrl+C, Ctrl+V)'), () =>
        store.duplicateSelection(),
      ),
      confirmDeleteButton(t('Elimina {n} nodi', { n: nodes.length }), () => store.deleteSelection()),
    ),
    h(
      'p',
      { class: 'hint' },
      t(
        'Shift+clic aggiunge o toglie un nodo; Shift+trascina sullo sfondo seleziona un’area. Trascinando un nodo si muovono tutti.',
      ),
    ),
  );
}
