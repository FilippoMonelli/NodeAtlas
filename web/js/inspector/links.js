// The "Collegamenti" section of a node: what it is linked to, with the ports used.

import { TYPES } from '../config.js';
import { hasPorts } from '../geometry.js';
import { h } from '../dom.js';
import { iconButton } from '../icons.js';
import { nodeLink, section } from './widgets.js';
import { t } from '../i18n.js';

export function linksSection(node, ctx) {
  const { store } = ctx;
  const incoming = store.edges.filter((e) => e.to === node.id);
  const outgoing = store.edges.filter((e) => e.from === node.id);

  const portText = (target, port) => (hasPorts(target) && port ? t(' · porta {port}', { port }) : '');

  /** One row per link: the node on the other side, ports and a button to open the link. */
  function row(edge, end) {
    const other = store.node(edge[end]);
    if (!other) return null;
    const mine = end === 'to' ? edge.fp : edge.tp;
    const theirs = end === 'to' ? edge.tp : edge.fp;
    return h(
      'div',
      { class: 'lk' },
      mine && hasPorts(node) ? h('span', { class: 'port-badge', title: t('Porta di questo nodo') }, `p.${mine}`) : null,
      nodeLink(other, store),
      h(
        'button',
        { type: 'button', class: 'link', onclick: () => store.select({ kind: 'edge', id: edge.id }) },
        `${edge.label || t('dettagli')}${portText(other, theirs)}`,
      ),
      edge.auto
        ? null
        : iconButton(
            'x',
            t('Rimuovi collegamento'),
            () => {
              store.removeEdge(edge.id);
              ctx.render();
            },
            'small',
          ),
    );
  }

  /** Links of a node. `end` is the edge field naming the node on the other side. */
  function group(title, edges, end) {
    const box = h('div', { class: 'lk-group' }, h('span', { class: 'lbl' }, title));
    if (!edges.length) box.append(h('span', { class: 'muted hint' }, t('Nessuno')));
    for (const edge of edges) box.append(...[row(edge, end)].filter(Boolean));
    return box;
  }

  /** Drop-down that creates a link when a node is chosen (an alternative to dragging). */
  function addSelect(label, excludedIds, create) {
    const candidates = store.nodes.filter((n) => n.id !== node.id && !excludedIds.has(n.id));
    if (!candidates.length) return null;
    const options = [
      ['', label],
      ...candidates.map((n) => [n.id, `${n.name || TYPES[n.type].label} · ${TYPES[n.type].label}`]),
    ];
    return h(
      'select',
      {
        'aria-label': label,
        value: '',
        onchange: (event) => {
          if (!event.target.value) return;
          create(event.target.value);
          ctx.render();
        },
      },
      options.map(([value, text]) => h('option', { value }, text)),
    );
  }

  // Network links have no direction: one list, and a node can be linked again (other ports).
  if (store.state.kind === 'network') {
    const box = h('div', { class: 'lk-group' }, h('span', { class: 'lbl' }, t('Collegato a')));
    // a patch cord between two ports of this node is both outgoing and incoming: list it once
    const all = [...outgoing.map((e) => [e, 'to']), ...incoming.filter((e) => e.from !== e.to).map((e) => [e, 'from'])];
    if (!all.length) box.append(h('span', { class: 'muted hint' }, t('Nessuno')));
    for (const [edge, end] of all) box.append(...[row(edge, end)].filter(Boolean));
    return section(
      t('Collegamenti'),
      box,
      addSelect(t('Aggiungi collegamento a…'), new Set(), (id) => store.addEdge(node.id, id)),
    );
  }

  return section(
    t('Collegamenti'),
    group(t('Riceve da'), incoming, 'from'),
    group(t('Invia a'), outgoing, 'to'),
    addSelect(t('Aggiungi: invia a…'), new Set(outgoing.map((e) => e.to)), (id) => store.addEdge(node.id, id)),
    addSelect(t('Aggiungi: riceve da…'), new Set(incoming.map((e) => e.from)), (id) => store.addEdge(id, node.id)),
  );
}
