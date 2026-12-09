// Inspector section for nodes with ports: how many, optional names, and what is plugged in.

import { TYPES } from '../config.js';
import { canLinkToItself, portCount } from '../geometry.js';
import { h } from '../dom.js';
import { section, textInput } from './widgets.js';
import { t } from '../i18n.js';

export function portsSection(node, ctx) {
  const { store } = ctx;
  const id = node.id;
  const spec = TYPES[node.type].ports;
  const count = portCount(node);

  const counter = h('input', {
    type: 'number',
    min: String(spec.min),
    max: String(spec.max),
    step: '1',
    value: String(count),
    'aria-label': spec.label,
    onchange: (event) => {
      const n = Math.round(Number(event.target.value));
      if (!Number.isFinite(n)) {
        event.target.value = String(portCount(store.node(id)));
        return;
      }
      store.setPortCount(id, n);
      ctx.render();
    },
  });

  // links on each port, to show what is connected and spot busy ports
  // (a patch cord between two ports of this same node shows the other port)
  const usage = new Map();
  const peerName = (other, otherPort) =>
    other.id === id ? t('porta {port} di questo nodo', { port: otherPort }) : other.name || TYPES[other.type].label;
  const add = (port, other, otherPort) => {
    if (port && other) usage.set(port, [...(usage.get(port) || []), peerName(other, otherPort)]);
  };
  for (const e of store.edges) {
    if (e.from === id) add(e.fp, store.node(e.to), e.tp);
    if (e.to === id) add(e.tp, store.node(e.from), e.fp);
  }

  const rows = [];
  for (let port = 1; port <= count; port += 1) {
    const peers = usage.get(port) || [];
    rows.push(
      h(
        'div',
        { class: 'port-row' },
        h('span', { class: 'port-n' }, String(port)),
        textInput(
          (node.portLabels || [])[port - 1],
          t('Nome (es. WAN, uplink)'),
          (v) => {
            store.editNode(
              id,
              (n) => {
                n.portLabels = Array.from({ length: portCount(n) }, (_, i) => (n.portLabels && n.portLabels[i]) || '');
                n.portLabels[port - 1] = v.slice(0, 24);
              },
              `plabel${id}${port}`,
            );
          },
          { 'aria-label': t('Nome della porta {port}', { port }) },
        ),
        h('span', { class: 'port-peers muted' }, peers.length ? `→ ${peers.join(', ')}` : '—'),
      ),
    );
  }

  const connected = usage.size;
  return section(
    t('Porte'),
    h('label', { class: 'fld' }, h('span', { class: 'lbl' }, spec.label), counter),
    h(
      'p',
      { class: 'hint' },
      t(
        '{connected} di {count} con almeno un collegamento. Trascina da una porta sullo schema per collegarla; una porta può avere più collegamenti.',
        { connected, count },
      ),
    ),
    canLinkToItself(node)
      ? h(
          'p',
          { class: 'hint' },
          t('Per una bretella tra due porte di questo patch panel, trascina da una porta all’altra.'),
        )
      : null,
    h(
      'details',
      { class: 'port-list' },
      h('summary', null, t('Nomi e collegamenti delle porte')),
      h('div', { class: 'lk-group' }, rows),
    ),
  );
}
