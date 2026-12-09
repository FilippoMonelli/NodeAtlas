// Inspector panel for a selected link between two nodes.

import { h } from '../dom.js';
import { hasPorts, portCount } from '../geometry.js';
import { closeButton, confirmDeleteButton, field, nodeLink, section, selectInput, textInput } from './widgets.js';
import { t } from '../i18n.js';

export function renderEdgeInspector(el, edge, ctx) {
  const { store } = ctx;
  const from = store.node(edge.from);
  const to = store.node(edge.to);
  const id = edge.id;

  el.append(
    h(
      'div',
      { class: 'insp-head' },
      h(
        'div',
        { class: 'insp-title' },
        h('span', { class: 'kicker' }, t('Collegamento')),
        h('strong', null, `${from ? from.name : '?'} → ${to ? to.name : '?'}`),
      ),
      closeButton(store),
    ),
  );

  // A link between a copy and a port of the level above mirrors one of the parent board.
  if (edge.auto) {
    el.append(
      section(
        '',
        h(
          'p',
          { class: 'hint' },
          t(
            'Questo collegamento rispecchia quello del progetto padre: etichetta e porte si cambiano lì, dove si può anche togliere. Qui puoi scrivere note e scegliere le VLAN.',
          ),
        ),
      ),
    );
  }

  el.append(
    section(
      '',
      field(
        t('Etichetta'),
        textInput(
          edge.label,
          t('es. SMB, Agent, Replica'),
          (v) =>
            store.editEdge(
              id,
              (e) => {
                e.label = v;
              },
              `elabel${id}`,
            ),
          { list: 'dl-edge', disabled: !!edge.auto },
        ),
      ),
      h(
        'label',
        { class: 'fld' },
        h('span', { class: 'lbl' }, t('Note e specifiche')),
        h('textarea', {
          placeholder: t('Protocollo, porte, banda, firewall…'),
          value: edge.note || '',
          oninput: (event) =>
            store.editEdge(
              id,
              (e) => {
                e.note = event.target.value;
              },
              `enote${id}`,
            ),
        }),
      ),
    ),
  );

  const vlans = store.state.vlans || [];
  const undirected = store.state.kind === 'network'; // network cables have no direction
  if (undirected && vlans.length) {
    const chosen = new Set(edge.vlans || []);
    el.append(
      section(
        'VLAN',
        ...vlans.map((v) =>
          h(
            'label',
            { class: 'vlan-pick' },
            h('input', {
              type: 'checkbox',
              checked: chosen.has(v.id),
              onchange: (event) =>
                store.editEdge(id, (e) => {
                  const next = new Set(e.vlans || []);
                  if (event.target.checked) next.add(v.id);
                  else next.delete(v.id);
                  // keep the order of the board's VLAN list
                  e.vlans = vlans.map((x) => x.id).filter((x) => next.has(x));
                }),
            }),
            h('i', { style: `background:${v.color}` }),
            h('span', null, `${v.id}${v.name ? ` · ${v.name}` : ''}`),
          ),
        ),
        chosen.size > 1
          ? h(
              'p',
              { class: 'hint' },
              t('Con due o più VLAN il collegamento è neutro e mostra l’elenco come etichetta.'),
            )
          : null,
      ),
    );
  }

  /** Which port of `node` the link uses (only for nodes that have ports). */
  function portPicker(node, key) {
    if (!hasPorts(node)) return null;
    // A patch cord on the same panel needs a port at both ends, and two different ones.
    const self = edge.from === edge.to;
    const otherPort = key === 'fp' ? edge.tp : edge.fp;
    const options = self ? [] : [['', t('Nessuna')]];
    for (let p = 1; p <= portCount(node); p += 1) {
      if (self && p === otherPort) continue;
      const name = (node.portLabels || [])[p - 1];
      options.push([String(p), name ? `${p} · ${name}` : String(p)]);
    }
    const select = selectInput(options, edge[key] ? String(edge[key]) : '', (v) => {
      store.editEdge(id, (e) => {
        e[key] = v ? Number(v) : null;
      });
    });
    select.disabled = !!edge.auto;
    return select;
  }

  const end = (label, node, key) =>
    node
      ? h('div', { class: 'lk end' }, h('span', { class: 'lbl' }, label), nodeLink(node, store), portPicker(node, key))
      : null;
  el.append(
    section(
      t('Estremi'),
      end(undirected ? t('Capo A') : t('Da'), from, 'fp'),
      end(undirected ? t('Capo B') : t('A'), to, 'tp'),
    ),
  );

  el.append(
    h(
      'div',
      { class: 'actions' },
      undirected || edge.auto
        ? null
        : h(
            'button',
            {
              type: 'button',
              class: 'btn',
              onclick: () => {
                store.reverseEdge(id);
                ctx.render();
              },
            },
            t('Inverti direzione'),
          ),
      edge.auto ? null : confirmDeleteButton(t('Elimina collegamento'), () => store.deleteSelection()),
    ),
  );
}
