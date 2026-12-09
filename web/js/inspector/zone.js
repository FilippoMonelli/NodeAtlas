// Inspector panel for a zone (a labelled rectangle that groups nodes).

import { TYPES } from '../config.js';
import { VLAN_COLORS } from '../model.js';
import { h } from '../dom.js';
import { closeButton, confirmDeleteButton, field, nodeLink, section, textInput } from './widgets.js';
import { t } from '../i18n.js';

export function renderZoneInspector(el, zone, ctx) {
  const { store } = ctx;
  const id = zone.id;

  el.append(
    h(
      'div',
      { class: 'insp-head' },
      h(
        'div',
        { class: 'insp-title' },
        h('span', { class: 'kicker' }, t('Zona')),
        h('strong', null, zone.name || t('Zona')),
      ),
      closeButton(store),
    ),
    section(
      '',
      field(
        t('Nome'),
        textInput(zone.name, t('es. Sede centrale, Rack 2, Comune di…'), (v) =>
          store.editZone(
            id,
            (z) => {
              z.name = v;
            },
            `zname${id}`,
          ),
        ),
      ),
      h(
        'div',
        { class: 'fld' },
        h('span', { class: 'lbl' }, t('Colore')),
        h(
          'div',
          { class: 'swatches', role: 'radiogroup', 'aria-label': t('Colore della zona') },
          VLAN_COLORS.map((color, i) =>
            h('button', {
              type: 'button',
              role: 'radio',
              'aria-checked': String(zone.ci === i),
              'aria-label': t('Colore {n}', { n: i + 1 }),
              class: `swatch${zone.ci === i ? ' on' : ''}`,
              style: `background:${color}`,
              onclick: () => {
                store.editZone(id, (z) => {
                  z.ci = i;
                });
                ctx.render();
              },
            }),
          ),
        ),
      ),
    ),
  );

  const inside = store.nodesInZone(id);
  el.append(
    section(
      t('Contiene'),
      inside.length
        ? inside.map((n) =>
            h('div', { class: 'lk' }, nodeLink(n, store), h('span', { class: 'muted' }, TYPES[n.type].label)),
          )
        : h(
            'p',
            { class: 'hint' },
            t(
              'Nessun nodo. Trascina i nodi dentro il rettangolo: da quel momento seguiranno la zona quando la sposti.',
            ),
          ),
    ),
  );

  el.append(
    h(
      'div',
      { class: 'actions' },
      confirmDeleteButton(t('Elimina zona (i nodi restano)'), () => store.deleteSelection()),
    ),
  );
}
