// "File → Cronologia versioni": who saved what and when, with restore.

import { h } from '../dom.js';
import { t, locale } from '../i18n.js';
import { describeDiff, diffBoards } from '../versions.js';

const when = (iso) => {
  try {
    return new Date(iso).toLocaleString(locale(), { dateStyle: 'short', timeStyle: 'short' });
  } catch {
    return iso;
  }
};

export function createHistory({ store, api, persistence, notify }) {
  let dialog = null;

  async function open() {
    dialog?.remove();
    dialog = h('dialog', { class: 'history', 'aria-label': t('Cronologia versioni') });
    document.body.append(dialog);
    dialog.addEventListener('close', () => dialog.remove());
    dialog.showModal();
    draw(h('p', { class: 'hint' }, t('Carico la cronologia…')));

    // Save what is pending first, so the current state is part of the history.
    try {
      await persistence.flush();
    } catch {
      /* the list still works */
    }
    let versions;
    try {
      versions = (await api.listVersions(store.boardId)).versions;
    } catch {
      draw(h('p', { class: 'hint' }, t('Impossibile caricare la cronologia.')));
      return;
    }
    show(versions, null);
  }

  function draw(...children) {
    dialog.replaceChildren(
      h(
        'div',
        { class: 'hist-head' },
        h('strong', null, t('Cronologia versioni')),
        h('button', { type: 'button', class: 'btn small', onclick: () => dialog.close() }, t('Chiudi')),
      ),
      ...children,
    );
  }

  function show(versions, selected, detail = null) {
    const list = h(
      'ol',
      { class: 'hist-list' },
      versions.map((v) =>
        h(
          'li',
          null,
          h(
            'button',
            {
              type: 'button',
              class: `hist-item${selected === v.id ? ' on' : ''}`,
              onclick: () => choose(versions, v),
            },
            h('strong', null, when(v.updated_at)),
            h(
              'span',
              null,
              t('{author} · {nodes} nodi · {edges} collegamenti', {
                author: v.author || t('utente rimosso'),
                nodes: v.nodes,
                edges: v.edges,
              }),
            ),
            v.label ? h('em', null, v.label) : null,
          ),
        ),
      ),
    );
    const side = h('div', { class: 'hist-detail' });
    if (!versions.length) side.append(h('p', { class: 'hint' }, t('Nessuna versione salvata.')));
    else if (!detail)
      side.append(
        h(
          'p',
          { class: 'hint' },
          t(
            'Scegli una versione per vedere cosa cambierebbe. Salvataggi ravvicinati dello stesso autore sono raggruppati.',
          ),
        ),
      );
    else {
      const diff = diffBoards(store.serialize(), detail.data);
      side.append(
        h('h3', null, t('Versione del {date}', { date: when(detail.updated_at) })),
        h(
          'p',
          { class: 'muted' },
          t('Salvata da {author}. Tornando a questa versione:', { author: detail.author || t('utente rimosso') }),
        ),
        h(
          'ul',
          null,
          describeDiff(diff).map((line) => h('li', null, line)),
        ),
      );
      if (!store.readOnly) {
        side.append(
          h(
            'button',
            {
              type: 'button',
              class: 'btn primary',
              disabled: diff.none,
              onclick: () => restore(detail),
            },
            t('Ripristina questa versione'),
          ),
          h('p', { class: 'hint' }, t('Il ripristino crea una nuova versione: quella attuale resta in cronologia.')),
        );
      }
    }
    draw(h('div', { class: 'hist-body' }, list, side));
  }

  async function choose(versions, v) {
    try {
      show(versions, v.id, await api.getVersion(store.boardId, v.id));
    } catch {
      notify(t('Impossibile leggere quella versione.'));
    }
  }

  async function restore(detail) {
    if (
      !window.confirm(
        t('Ripristinare la versione del {date}? La versione attuale resta in cronologia.', {
          date: when(detail.updated_at),
        }),
      )
    )
      return;
    try {
      await api.restoreVersion(store.boardId, detail.id);
      await persistence.reloadFromServer();
      dialog.close();
      notify(t('Versione ripristinata.'));
    } catch (error) {
      notify(error && error.status === 403 ? t('Non hai il permesso di ripristinare.') : t('Ripristino non riuscito.'));
    }
  }

  return { open };
}
