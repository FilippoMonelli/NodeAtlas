// Inspector sections of a sub-project node (which board it stands for, open it, unlink it, which ports appear
// inside it) and of the nodes the parent keeps inside a sub-project (its ports and the copies of its nodes).

import { TYPES } from '../config.js';
import { portCount } from '../geometry.js';
import { h } from '../dom.js';
import { boardPicker, section } from './widgets.js';
import { t } from '../i18n.js';

const nameOf = (node) => node.name || (TYPES[node.type] ? TYPES[node.type].label : '?');
const withPort = (name, port) => (port ? `${name} (${t('p.{port}', { port })})` : name);

/**
 * Ports of a sub-project node: ticked ones appear inside the sub-project as connection points. For each port,
 * what this board links to it (outside) and what the sub-project links to it (inside).
 */
function portsInside(node, info, ctx) {
  const { store } = ctx;
  const count = portCount(node);
  const exposed = new Set(node.exposed || []);
  const outside = new Map();
  for (const e of store.edges) {
    const [port, otherId, otherPort] =
      e.from === node.id ? [e.fp, e.to, e.tp] : e.to === node.id ? [e.tp, e.from, e.fp] : [];
    const other = port && otherId !== node.id ? store.node(otherId) : null;
    if (other) outside.set(port, [...(outside.get(port) || []), withPort(nameOf(other), otherPort)]);
  }
  const inside = (info && info.ports) || {};

  const rows = [];
  for (let port = 1; port <= count; port += 1) {
    const used = outside.has(port);
    const label = (node.portLabels || [])[port - 1];
    const peersInside = (inside[String(port)] || []).map((p) =>
      withPort(p.name || (TYPES[p.type] ? TYPES[p.type].label : '?'), p.port),
    );
    rows.push(
      h(
        'div',
        { class: 'xport' },
        h(
          'label',
          {
            class: 'xport-head',
            title: used ? t('Usata da un collegamento di questa lavagna: compare sempre nel sotto-progetto.') : null,
          },
          h('input', {
            type: 'checkbox',
            checked: used || exposed.has(port),
            disabled: used,
            'aria-label': t('Mostra la porta {port} nel sotto-progetto', { port }),
            onchange: (event) => {
              store.setExposed(node.id, port, event.target.checked);
              ctx.render();
            },
          }),
          h('span', { class: 'port-n' }, String(port)),
          h('span', null, label || t('Porta {n}', { n: port })),
        ),
        used || exposed.has(port)
          ? h(
              'div',
              { class: 'xport-peers muted' },
              h('span', null, `${t('Fuori')}: ${used ? outside.get(port).join(', ') : '—'}`),
              node.sub ? h('span', null, `${t('Dentro')}: ${peersInside.length ? peersInside.join(', ') : '—'}`) : null,
            )
          : null,
      ),
    );
  }

  return h(
    'details',
    { class: 'port-list xports', open: exposed.size || outside.size ? true : null },
    h('summary', null, t('Porte nel sotto-progetto')),
    h(
      'p',
      { class: 'hint' },
      t(
        'Le porte spuntate compaiono dentro il sotto-progetto come punti a cui collegare i suoi dispositivi. Ciò che colleghi qui a una porta compare dentro come copia, collegata a quella porta: le modifiche alla copia valgono anche qui.',
      ),
    ),
    info && info.status === 'ok' && info.can_edit === false
      ? h(
          'p',
          { class: 'hint warn' },
          t(
            'Non puoi modificare il sotto-progetto: porte e copie si aggiorneranno quando lo aprirà chi può modificarlo.',
          ),
        )
      : null,
    h('div', { class: 'lk-group' }, rows),
  );
}

/** Inside a sub-project: what a port of the level above, or a copy of a node of the parent board, is. */
export function managedSection(node, ctx) {
  const { store } = ctx;
  const parent = store.parent;
  const board = parent ? parent.name : null;
  const open =
    parent && parent.id
      ? h(
          'a',
          { class: 'btn', href: store.boardHref(parent.id, node.mirror ? node.mirror.node : parent.node) },
          node.mirror ? t('Apri l’originale') : t('Apri il progetto padre'),
        )
      : null;
  const readOnly =
    parent && !parent.canEdit
      ? h(
          'p',
          { class: 'hint warn' },
          t('Non hai i permessi per modificare «{board}»: qui è in sola lettura.', { board: board || '?' }),
        )
      : null;

  if (node.type === 'uplink') {
    return section(
      t('Porta di ingresso'),
      h(
        'p',
        { class: 'sub-status' },
        board
          ? t('Porta {port} del nodo sotto-progetto in «{board}».', { port: node.uplink, board })
          : t('Porta {port} del nodo sotto-progetto nel progetto padre.', { port: node.uplink }),
      ),
      h(
        'p',
        { class: 'hint' },
        t(
          'Collega qui i dispositivi di questa lavagna che si attaccano a quella porta. Il nome è quello della porta nel progetto padre: cambiarlo qui lo cambia anche lì.',
        ),
      ),
      readOnly,
      open,
    );
  }
  return section(
    t('Copia dal progetto padre'),
    h(
      'p',
      { class: 'sub-status' },
      board ? t('Copia di un nodo di «{board}».', { board }) : t('Copia di un nodo del progetto padre.'),
    ),
    h(
      'p',
      { class: 'hint' },
      t(
        'Nome, dettagli, note, campi aggiuntivi e porte sono gli stessi nelle due lavagne: una modifica qui vale anche lì. Posizione e collegamenti restano propri di ogni lavagna.',
      ),
    ),
    readOnly,
    open,
  );
}

export function subprojectSection(node, ctx) {
  const { store, api } = ctx;
  const id = node.id;
  const box = h('div', { class: 'ref-box' });

  const setChild = (summary) => {
    store.addSubInfo(summary.id, {
      status: 'ok',
      name: summary.name,
      kind: summary.kind,
      nodes: summary.nodes,
      edges: summary.edges,
    });
    // The node keeps its own label: copying the child's name into it would show that name to people who
    // cannot open the child board.
    store.editNode(id, (n) => {
      n.sub = { board: summary.id };
    });
    ctx.render();
  };
  const unlink = () => {
    store.editNode(id, (n) => {
      delete n.sub;
    });
    ctx.render();
  };

  if (!node.sub) {
    const { start, picker } = boardPicker({
      label: t('Scegli la lavagna…'),
      load: () => api.subprojectCandidates(store.boardId),
      empty: t(
        'Nessuna lavagna disponibile: devono essere accessibili, non già sotto-progetto di un’altra e non creare un ciclo.',
      ),
      onPick: setChild,
    });
    // Create a new, empty board from here: only the name is asked, the kind is the one of this board.
    const creator = h('div', { class: 'ref-picker' });
    const create = h(
      'button',
      {
        type: 'button',
        class: 'btn',
        onclick: () => {
          const input = h('input', { type: 'text', placeholder: t('Nome della nuova lavagna'), maxlength: '200' });
          const message = h('p', { class: 'hint' });
          const go = h('button', { type: 'button', class: 'btn primary' }, t('Crea e collega'));
          const submit = async () => {
            const name = input.value.trim();
            if (!name) {
              message.textContent = t('Scrivi il nome della lavagna.');
              input.focus();
              return;
            }
            go.disabled = true;
            input.disabled = true;
            message.textContent = t('Creo la lavagna…');
            try {
              const board = await api.createBoard(name, store.state.kind);
              setChild({ id: board.id, name: board.name, kind: board.kind, nodes: 0, edges: 0 });
            } catch {
              go.disabled = false;
              input.disabled = false;
              message.textContent = t('Impossibile creare la lavagna.');
            }
          };
          go.addEventListener('click', submit);
          input.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              submit();
            }
          });
          creator.replaceChildren(input, go, message);
          input.focus();
        },
      },
      t('Crea una nuova lavagna…'),
    );
    box.append(start, picker, create, creator);
  } else {
    const info = store.subInfo.get(node.sub.board);
    if (!info) {
      box.append(h('p', { class: 'hint' }, t('Carico lo stato della lavagna collegata…')));
    } else if (info.status === 'ok') {
      box.append(
        h(
          'p',
          { class: 'sub-status' },
          h('strong', null, info.name),
          Number.isInteger(info.nodes)
            ? h(
                'span',
                { class: 'muted' },
                t(' · {nodes} nodi, {edges} collegamenti', { nodes: info.nodes, edges: info.edges }),
              )
            : null,
        ),
        h('a', { class: 'btn primary', href: store.boardHref(node.sub.board) }, t('Apri il sotto-progetto')),
        h('button', { type: 'button', class: 'btn', onclick: unlink }, t('Scollega')),
      );
    } else if (info.status === 'denied') {
      box.append(
        h(
          'p',
          { class: 'sub-status warn' },
          t('Accesso non consentito: non hai i permessi per vedere la lavagna collegata.'),
        ),
        h('button', { type: 'button', class: 'btn', onclick: unlink }, t('Scollega')),
      );
    } else {
      box.append(
        h('p', { class: 'sub-status warn' }, t('La lavagna collegata non esiste più: la catena è interrotta.')),
        h('button', { type: 'button', class: 'btn', onclick: unlink }, t('Scollega')),
      );
    }
  }

  return section(
    t('Sotto-progetto'),
    box,
    h(
      'p',
      { class: 'hint' },
      t(
        'Il nodo rappresenta un’altra lavagna. Doppio clic sul nodo per aprirla. Le porte servono ad agganciare i collegamenti di questo livello.',
      ),
    ),
    portsInside(node, node.sub ? store.subInfo.get(node.sub.board) : null, ctx),
  );
}
