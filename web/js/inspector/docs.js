// "Documentazione": the documentation pages that cite this board or node (see wiki/), and a link to write one.

import { h } from '../dom.js';
import { section } from './widgets.js';
import { t } from '../i18n.js';

/**
 * `docs` comes from main.js: { load() → Promise<{ pages, new_url, can_create }> } (cached for a short time).
 * `nodeId` empty = the whole board (the summary panel): every page that cites the board, with or without a node.
 */
export function docsSection(ctx, nodeId = '') {
  const { docs, store } = ctx;
  if (!docs) return null;
  const list = h('div', { class: 'docs-list' }, h('p', { class: 'hint' }, t('Carico la documentazione…')));
  const box = section(t('Documentazione'), list);

  docs
    .load()
    .then((answer) => {
      const pages = answer.pages.filter((p) => !nodeId || p.node === nodeId);
      const seen = new Set();
      const unique = pages.filter((p) => (seen.has(p.url) ? false : seen.add(p.url)));
      list.replaceChildren(
        ...unique.map((p) =>
          h('a', { class: 'doc-link', href: p.url }, h('span', null, p.title), h('small', null, p.space)),
        ),
        unique.length
          ? null
          : h(
              'p',
              { class: 'hint' },
              nodeId
                ? t('Nessuna pagina parla di questo nodo.')
                : t('Nessuna pagina di documentazione cita questa lavagna.'),
            ),
      );
      if (answer.can_create !== false) {
        const query = new URLSearchParams({ board: store.boardId });
        if (nodeId) query.set('node', nodeId);
        list.append(
          h(
            'a',
            { class: 'btn doc-new', href: `${answer.new_url}?${query}` },
            nodeId ? t('Scrivi una pagina su questo nodo') : t('Scrivi una pagina su questa lavagna'),
          ),
        );
      }
    })
    .catch(() => {
      list.replaceChildren(h('p', { class: 'hint' }, t('Documentazione non disponibile.')));
    });
  return box;
}
