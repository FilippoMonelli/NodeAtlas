// "Ospitati" / "Incorporato in" section: VMs, containers and services that run on a server are embedded in it
// (geometry.js, "hosting"). The same can be done by dragging a node onto its host on the board; here it also
// works from the keyboard.

import { TYPES } from '../config.js';
import { h } from '../dom.js';
import { EMBEDDABLE, canEmbed, canHostType } from '../geometry.js';
import { t } from '../i18n.js';
import { field, nodeLink, section, selectInput } from './widgets.js';

const GUEST_TYPES = ['vm', 'container', 'service'];

export function hostingApplies(node, store) {
  return (
    store.state.kind === 'network' &&
    !node.mirror &&
    (EMBEDDABLE.has(node.type) || GUEST_TYPES.some((type) => canHostType(node, type)))
  );
}

const label = (node) => `${node.name || TYPES[node.type].label} (${TYPES[node.type].label})`;

export function hostingSection(node, ctx) {
  const { store } = ctx;
  const parts = [];

  if (EMBEDDABLE.has(node.type)) {
    const hosts = store.nodes.filter((other) => canEmbed(store.nodes, node, other));
    const options = [['', t('Nessuno: nodo libero sulla lavagna')], ...hosts.map((host) => [host.id, label(host)])];
    parts.push(
      field(
        t('Incorporato in'),
        selectInput(options, node.host || '', (value) => {
          store.setHost(node.id, value || null, { beside: true });
          store.select({ kind: 'node', id: node.id });
          ctx.render();
        }),
      ),
    );
    parts.push(
      h(
        'p',
        { class: 'hint' },
        node.host
          ? t('Trascinalo fuori dal server per renderlo di nuovo un nodo libero.')
          : t('Puoi anche trascinarlo sul server (o sulla VM) che lo esegue.'),
      ),
    );
  }

  const types = GUEST_TYPES.filter((type) => canHostType(node, type));
  if (types.length) {
    const guests = store.guestsOf(node.id);
    parts.push(
      h(
        'div',
        { class: 'hosting-guests' },
        h('span', { class: 'lbl' }, t('Ospitati')),
        guests.length
          ? h(
              'ul',
              { class: 'lk-list' },
              guests.map((guest) => h('li', null, nodeLink(guest, store))),
            )
          : h(
              'p',
              { class: 'hint' },
              t('Nessuna macchina, container o servizio: aggiungili qui o trascinali sul nodo.'),
            ),
      ),
    );
    parts.push(
      h(
        'div',
        { class: 'hosting-add' },
        types.map((type) =>
          h(
            'button',
            {
              type: 'button',
              class: 'btn small',
              onclick: () => {
                store.addEmbedded(node.id, type);
              },
            },
            `+ ${TYPES[type].label}`,
          ),
        ),
      ),
    );
  }
  return section(t('Ospitati e host'), ...parts);
}
