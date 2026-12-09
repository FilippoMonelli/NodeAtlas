// Link from a node to another board (or to a node of another board): one click to open it.

import { h } from '../dom.js';
import { boardPicker, section, selectInput } from './widgets.js';
import { t } from '../i18n.js';

const WHOLE_BOARD = '';

export function refSection(node, ctx) {
  const { store, api } = ctx;
  const id = node.id;
  if (!api || !store.refUrl) return null;

  const box = h('div', { class: 'ref-box' });
  const setRef = (ref) => {
    store.editNode(id, (n) => {
      if (ref) n.ref = ref;
      else delete n.ref;
    });
    ctx.render();
  };

  if (node.ref) {
    box.append(
      h(
        'a',
        { class: 'btn', href: store.refUrl(node.ref) },
        t('Apri: {name}', { name: node.ref.name || t('altra lavagna') }),
      ),
      h('button', { type: 'button', class: 'btn danger', onclick: () => setRef(null) }, t('Rimuovi collegamento')),
    );
  } else {
    const { start, picker } = boardPicker({
      label: t('Collega a un’altra lavagna…'),
      load: async () => (await api.listBoards()).boards.filter((b) => b.id !== store.boardId),
      empty: t('Non ci sono altre lavagne a cui collegarsi.'),
      onPick: async (board, area) => {
        area.replaceChildren(h('p', { class: 'hint' }, t('Carico i nodi…')));
        try {
          const full = await api.getBoard(board.id);
          const nodes = (full.data && full.data.nodes) || [];
          area.replaceChildren(
            selectInput(
              [
                ['__none__', t('Scegli il nodo…')],
                [WHOLE_BOARD, t('Tutta la lavagna')],
                ...nodes.map((n) => [n.id, n.name || n.type]),
              ],
              '__none__',
              (nodeId) => {
                if (nodeId === '__none__') return;
                const target = nodes.find((n) => n.id === nodeId);
                setRef({
                  board: board.id,
                  node: nodeId,
                  name: target ? `${board.name} · ${target.name || target.type}` : board.name,
                });
              },
            ),
          );
        } catch {
          area.replaceChildren(h('p', { class: 'hint' }, t('Impossibile caricare quella lavagna.')));
        }
      },
    });
    box.append(start, picker);
  }

  return section(
    t('Collegamento ad altra lavagna'),
    box,
    h('p', { class: 'hint' }, t('Sul nodo compare un’icona: un clic apre l’altra lavagna e mostra il nodo scelto.')),
  );
}
