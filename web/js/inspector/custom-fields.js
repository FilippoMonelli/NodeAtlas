// Free-form "name: value" fields on a node (RPO, RTO, contact person, runbook...).

import { h } from '../dom.js';
import { iconButton } from '../icons.js';
import { section, textInput } from './widgets.js';
import { t } from '../i18n.js';

export function customFieldsSection(node, ctx) {
  const { store } = ctx;
  const id = node.id;

  const rows = (node.custom || []).map((entry, index) =>
    h(
      'div',
      { class: 'kv' },
      textInput(
        entry.k,
        t('Campo'),
        (v) => {
          store.editNode(
            id,
            (n) => {
              n.custom[index].k = v;
            },
            `ck${index}`,
          );
        },
        { list: 'dl-keys', 'aria-label': t('Nome del campo') },
      ),
      textInput(
        entry.v,
        t('Valore'),
        (v) => {
          store.editNode(
            id,
            (n) => {
              n.custom[index].v = v;
            },
            `cv${index}`,
          );
        },
        { 'aria-label': t('Valore') },
      ),
      iconButton(
        'x',
        t('Rimuovi campo'),
        () => {
          store.editNode(id, (n) => {
            n.custom.splice(index, 1);
          });
          ctx.render();
        },
        'small',
      ),
    ),
  );

  return section(
    t('Campi aggiuntivi'),
    h('div', { class: 'lk-group' }, rows),
    h(
      'button',
      {
        type: 'button',
        class: 'btn',
        onclick: () => {
          store.editNode(id, (n) => {
            n.custom.push({ k: '', v: '' });
          });
          ctx.render();
          /** @type {NodeListOf<HTMLInputElement>} */
          const inputs = document.querySelectorAll('#inspector .kv input');
          if (inputs.length >= 2) inputs[inputs.length - 2].focus();
        },
      },
      t('Aggiungi campo'),
    ),
  );
}
