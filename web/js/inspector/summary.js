// What the side panel shows when nothing is selected: counts, checks and a short guide.

import { KINDS, TYPES, typesOfKind } from '../config.js';
import { runChecks } from '../checks.js';
import { h } from '../dom.js';
import { docsSection } from './docs.js';
import { section } from './widgets.js';
import { vlansSection } from './vlans.js';
import { t } from '../i18n.js';

/** Online / offline / waiting counts of the monitored nodes, or null when none is monitored. */
export function liveCounts(store) {
  const monitored = store.nodes.filter((n) => n.monitor);
  if (!monitored.length) return null;
  let up = 0;
  let down = 0;
  for (const node of monitored) {
    const status = store.liveStatus.get(node.id);
    if (status && (status.state === 'up' || status.state === 'degraded')) up += 1;
    else if (status && status.state === 'down') down += 1;
  }
  return { up, down, waiting: monitored.length - up - down, total: monitored.length };
}

function liveSection(store, focusNode) {
  const counts = liveCounts(store);
  if (!counts) return [];
  const line = h('p', { class: 'live-summary' });
  const draw = () => {
    const c = liveCounts(store) || counts;
    line.replaceChildren(
      h('span', { class: 'live-up' }, t('{n} raggiungibili', { n: c.up })),
      ' · ',
      h('span', { class: c.down ? 'live-down' : '' }, t('{n} non raggiungibili', { n: c.down })),
      c.waiting ? ` · ${t('{n} in attesa', { n: c.waiting })}` : '',
    );
  };
  draw();
  const off = store.on('status', () => {
    if (!line.isConnected) off();
    else draw();
  });
  const downNodes = store.nodes.filter((n) => n.monitor && (store.liveStatus.get(n.id) || {}).state === 'down');
  return [
    section(
      t('Stato in tempo reale'),
      line,
      ...downNodes.slice(0, 8).map((node) =>
        h(
          'button',
          {
            type: 'button',
            class: 'issue',
            onclick: () => {
              store.select({ kind: 'node', id: node.id });
              focusNode(node.id);
            },
          },
          t('{name} non risponde', { name: node.name || t('Senza nome') }),
        ),
      ),
    ),
  ];
}

export function renderSummary(el, ctx) {
  const { store, focusNode } = ctx;
  const board = store.state;
  const counts = typesOfKind(board.kind).map((type) => {
    const n = board.nodes.filter((node) => node.type === type).length;
    return t('{n} {type}', { n, type: TYPES[type].label.toLowerCase() });
  });
  const problems = runChecks(board);

  el.append(
    h(
      'div',
      { class: 'insp-head' },
      h(
        'div',
        { class: 'insp-title' },
        h('span', { class: 'kicker' }, t('Lavagna')),
        h('strong', null, board.name || KINDS[board.kind].defaultName),
      ),
    ),

    h(
      'div',
      { class: 'counts' },
      t('{counts} · {edges} collegamenti', { counts: counts.join(' · '), edges: board.edges.length }),
    ),

    section(
      t('Verifiche'),
      problems.length
        ? problems.map((problem) =>
            h(
              'button',
              {
                type: 'button',
                class: 'issue',
                onclick: () => {
                  store.select({ kind: 'node', id: problem.id });
                  focusNode(problem.id);
                },
              },
              problem.text,
            ),
          )
        : h(
            'p',
            { class: 'ok' },
            board.nodes.length
              ? t('Nessuna anomalia nel grafo.')
              : t('Aggiungi i primi nodi per attivare le verifiche.'),
          ),
    ),

    ...(board.kind === 'network' && store.monitoring ? liveSection(store, focusNode) : []),

    ...(board.kind === 'network' ? [vlansSection(ctx)] : []),

    ...[docsSection(ctx)].filter(Boolean),

    section(
      t('Come si usa'),
      h(
        'p',
        { class: 'hint' },
        board.kind === 'network'
          ? t(
              'Trascina un nodo per spostarlo: i collegamenti lo seguono. Per collegare, trascina da una porta di switch, firewall o access point (o dal pallino sul bordo destro di un client) verso un altro nodo o una sua porta. Una porta può avere più collegamenti. Seleziona un nodo o un collegamento per scriverne le specifiche.',
            )
          : t(
              'Trascina un nodo per spostarlo: i collegamenti lo seguono. Dal pallino sul bordo destro di un nodo trascina verso un altro nodo per collegarli. Seleziona un nodo o un collegamento per scriverne le specifiche.',
            ),
      ),
      h(
        'p',
        { class: 'hint' },
        board.kind === 'network'
          ? t('Rotella con Ctrl per lo zoom, rotella semplice o trascinamento per spostarti.')
          : t(
              'I job con una pianificazione compaiono nel Calendario. Rotella con Ctrl per lo zoom, rotella semplice o trascinamento per spostarti.',
            ),
      ),
    ),
  );
}
