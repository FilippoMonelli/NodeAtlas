// Board-level list of VLANs: id, name, subnet and the colour used for links.

import { VLAN_COLORS } from '../model.js';
import { parseCidr } from '../netaddr.js';
import { h } from '../dom.js';
import { iconButton } from '../icons.js';
import { section } from './widgets.js';
import { t } from '../i18n.js';

export function vlansSection(ctx) {
  const { store } = ctx;
  const list = () => store.state.vlans.map((v) => ({ ...v }));
  const update = (mutate, redraw = false) => {
    const next = list();
    mutate(next);
    store.setVlans(next);
    if (redraw) ctx.render();
  };

  const rows = store.state.vlans.map((vlan, i) => {
    const bad = vlan.subnet && !parseCidr(vlan.subnet);
    return h(
      'div',
      { class: 'vlan-row' },
      h('input', {
        type: 'color',
        value: vlan.color,
        'aria-label': t('Colore VLAN {id}', { id: vlan.id }),
        onchange: (event) =>
          update((l) => {
            l[i].color = event.target.value;
          }),
      }),
      h('strong', { class: 'vlan-id' }, vlan.id),
      h('input', {
        type: 'text',
        value: vlan.name,
        placeholder: t('Nome'),
        'aria-label': t('Nome VLAN {id}', { id: vlan.id }),
        onchange: (event) =>
          update((l) => {
            l[i].name = event.target.value;
          }),
      }),
      h('input', {
        type: 'text',
        value: vlan.subnet,
        placeholder: '192.168.10.0/24',
        'aria-label': t('Subnet VLAN {id}', { id: vlan.id }),
        class: bad ? 'invalid' : '',
        title: bad ? t('Subnet non valida') : '',
        onchange: (event) =>
          update((l) => {
            l[i].subnet = event.target.value;
          }, true),
      }),
      iconButton(
        'x',
        t('Rimuovi VLAN {id}', { id: vlan.id }),
        () =>
          update((l) => {
            l.splice(i, 1);
          }, true),
        'small',
      ),
    );
  });

  const idInput = h('input', {
    type: 'text',
    placeholder: t('ID (es. 10)'),
    'aria-label': t('ID della nuova VLAN'),
    maxlength: 12,
  });
  const add = () => {
    const id = idInput.value.trim();
    if (!id || store.state.vlans.some((v) => v.id === id)) return;
    update((l) => {
      l.push({ id, name: '', subnet: '', color: VLAN_COLORS[l.length % VLAN_COLORS.length] });
    }, true);
  };
  idInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') add();
  });

  return section(
    'VLAN',
    ...rows,
    store.state.vlans.length
      ? null
      : h(
          'p',
          { class: 'hint' },
          t('Definisci le VLAN per colorare i collegamenti e controllare che gli IP stiano nella subnet giusta.'),
        ),
    h(
      'div',
      { class: 'vlan-add' },
      idInput,
      h('button', { type: 'button', class: 'btn', onclick: add }, t('Aggiungi VLAN')),
    ),
  );
}
