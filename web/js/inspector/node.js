// Inspector panel for a selected node.

import { TYPES, isManaged, isMonitorable, typesOfKind } from '../config.js';
import { h } from '../dom.js';
import { typeIcon } from '../icons.js';
import { defaultSchedule, nextColorIndex } from '../model.js';
import { protectionSection, spaceSection } from './analysis.js';
import { customFieldsSection } from './custom-fields.js';
import { docsSection } from './docs.js';
import { hostingApplies, hostingSection } from './hosting.js';
import { inventoryApplies, inventorySection } from './inventory.js';
import { linksSection } from './links.js';
import { nodeSections } from './extensions.js';
import { portsSection } from './ports.js';
import { refSection } from './ref.js';
import { scheduleSection } from './schedules.js';
import { managedSection, subprojectSection } from './subproject.js';
import { closeButton, confirmDeleteButton, field, section, selectInput, textInput } from './widgets.js';
import { t } from '../i18n.js';

export function renderNodeInspector(el, node, ctx) {
  const { store } = ctx;
  const id = node.id;
  const type = TYPES[node.type];
  // an entry port without a name is called by its number, as on the board
  const fallback = node.type === 'uplink' ? t('Porta {n}', { n: node.uplink }) : t('Senza nome');
  const title = h('strong', null, node.name || fallback);

  el.append(
    h(
      'div',
      { class: 'insp-head' },
      h('span', { class: `ico ty-${node.type}`, html: typeIcon(node.type) }),
      h('div', { class: 'insp-title' }, h('span', { class: 'kicker' }, type.label), title, nodeIdLine(id)),
      closeButton(store),
    ),
  );

  const managed = isManaged(node);
  const uplink = node.type === 'uplink';
  if (managed) el.append(managedSection(node, ctx));
  // What a copy shares with its original is read-only here when the parent board cannot be changed.
  const locked = managed && !!store.parent && !store.parent.canEdit;
  const shared = (sec) => {
    if (sec) sec.classList.add('shared');
    return sec;
  };

  el.append(
    shared(
      section(
        '',
        field(
          uplink ? t('Nome della porta') : t('Nome'),
          textInput(
            node.name,
            uplink ? t('es. WAN, uplink') : t('Nome'),
            (v) => {
              title.textContent = v || fallback;
              store.editNode(
                id,
                (n) => {
                  n.name = v;
                },
                `name${id}`,
              );
            },
            { id: 'f-name', maxlength: uplink ? '24' : null },
          ),
        ),
        // a copy keeps the type of its original; a port of the level above has no other type
        managed
          ? null
          : field(
              t('Tipo'),
              selectInput(
                typesOfKind(store.state.kind).map((kind) => [kind, TYPES[kind].label]),
                node.type,
                (v) => {
                  store.editNode(id, (n) => {
                    n.type = v;
                    if (!isMonitorable(v)) delete n.monitor;
                    if (v === 'job') {
                      if (!n.schedules) n.schedules = [defaultSchedule()];
                      n.ci = nextColorIndex(store.nodes);
                    }
                    const spec = TYPES[v].ports;
                    if (spec && !n.ports) {
                      n.ports = spec.default;
                      n.portLabels = new Array(spec.default).fill('');
                    }
                  });
                  ctx.render();
                },
              ),
            ),
      ),
    ),
  );

  if (type.fields.length) {
    el.append(
      shared(
        section(
          t('Dettagli'),
          ...type.fields.map((f) => {
            const current = (node.fields || {})[f.k] || '';
            const onChange = (v) =>
              store.editNode(
                id,
                (n) => {
                  n.fields[f.k] = v;
                },
                `f${id}${f.k}`,
              );
            return field(
              f.label,
              f.options ? selectInput(f.options, current, onChange) : textInput(current, f.ph, onChange),
            );
          }),
        ),
      ),
    );
  }

  if (node.type === 'subproject') el.append(subprojectSection(node, ctx));
  for (const extra of nodeSections) if (extra.applies(node, store)) el.append(extra.render(node, ctx));
  if (hostingApplies(node, store)) el.append(hostingSection(node, ctx));
  if (inventoryApplies(node, store)) el.append(inventorySection(node, ctx));
  if (type.ports && !node.host) el.append(shared(portsSection(node, ctx)));
  if (node.type === 'source') el.append(protectionSection(node, ctx));
  if (node.type === 'repo' || node.type === 'offsite') el.append(...[spaceSection(node, ctx)].filter(Boolean));
  if (node.type === 'job') el.append(shared(scheduleSection(node, ctx)));

  el.append(
    shared(
      section(
        t('Note e specifiche'),
        h('textarea', {
          'aria-label': t('Note e specifiche'),
          placeholder: t('Procedure, percorsi, vincoli, note per il restore…'),
          value: node.notes || '',
          oninput: (event) =>
            store.editNode(
              id,
              (n) => {
                n.notes = event.target.value;
              },
              `notes${id}`,
            ),
        }),
      ),
    ),
  );

  el.append(...[docsSection(ctx, id)].filter(Boolean));
  el.append(shared(customFieldsSection(node, ctx)));
  el.append(...[refSection(node, ctx)].filter(Boolean));
  el.append(linksSection(node, ctx));

  if (managed) {
    // removed from the parent board, never here (it would come back at the next update)
    el.append(
      h(
        'p',
        { class: 'hint' },
        uplink
          ? t('Per toglierla, nel progetto padre togli la spunta dalla porta e i collegamenti che la usano.')
          : t('Per toglierla, nel progetto padre rimuovi il collegamento tra l’originale e il sotto-progetto.'),
      ),
    );
  } else {
    el.append(
      h(
        'div',
        { class: 'actions' },
        h('button', { type: 'button', class: 'btn', onclick: () => store.duplicateNode(id) }, t('Duplica')),
        confirmDeleteButton(t('Elimina nodo'), () => store.deleteSelection()),
      ),
    );
  }

  if (locked) {
    el.querySelectorAll('.shared input, .shared textarea, .shared select, .shared button').forEach((control) => {
      control.disabled = true;
    });
  }
}

/** The node id (used by the documentation links [[board:ID#NODE]]): selectable, with a copy button where the browser allows it. */
function nodeIdLine(id) {
  const line = h(
    'span',
    { class: 'node-id' },
    h('span', null, t('ID')),
    h('code', { title: t('ID del nodo, per i link della documentazione') }, id),
  );
  if (navigator.clipboard && window.isSecureContext) {
    const button = h(
      'button',
      { type: 'button', class: 'copy-id', title: t('Copia l’ID'), 'aria-label': t('Copia l’ID') },
      t('Copia'),
    );
    button.addEventListener('click', () => {
      navigator.clipboard
        .writeText(id)
        .then(() => {
          button.textContent = t('Copiato');
          setTimeout(() => {
            button.textContent = t('Copia');
          }, 1500);
        })
        .catch(() => {});
    });
    line.append(button);
  }
  return line;
}
