// Top bar: board name, view tabs, undo/redo and the save status.

import { icon } from '../icons.js';
import { t } from '../i18n.js';

const STATUS_TEXT = () => ({
  ready: t('Pronto'),
  saved: t('Salvato sul server'),
  pending: t('Modifiche in sospeso…'),
  saving: t('Salvataggio…'),
  error: t('Salvataggio non riuscito, riprovo…'),
  offline: t('Server non raggiungibile'),
  conflict: t('Conflitto di versione'),
  session: t('Sessione scaduta: accedi di nuovo (le modifiche non sono salvate)'),
  forbidden: t('Non hai il permesso di salvare'),
  rejected: t('Salvataggio rifiutato dal server'),
  readonly: t('Sola lettura'),
});

export function createHeader({ store, onTab }) {
  const $ = (id) => document.getElementById(id);
  const name = /** @type {HTMLInputElement} */ ($('boardName'));
  const undo = /** @type {HTMLButtonElement} */ ($('undo'));
  const redo = /** @type {HTMLButtonElement} */ ($('redo'));
  const status = $('status');

  undo.innerHTML = icon('undo');
  redo.innerHTML = icon('redo');
  $('zOut').innerHTML = icon('minus');
  $('zIn').innerHTML = icon('plus');
  $('zFit').innerHTML = icon('fit');

  name.value = store.state.name || '';
  name.addEventListener('input', () => store.rename(name.value));
  undo.addEventListener('click', () => store.undo());
  redo.addEventListener('click', () => store.redo());

  function refreshHistory() {
    undo.disabled = !store.canUndo;
    redo.disabled = !store.canRedo;
  }
  function refreshName() {
    if (document.activeElement !== name) name.value = store.state.name || '';
  }
  store.on('commit', refreshHistory);
  store.on('restore', () => {
    refreshHistory();
    name.value = store.state.name || '';
  });
  store.on('meta', refreshName);
  refreshHistory();

  const tabs = { board: $('tabBoard'), calendar: $('tabCal') };
  function showTab(which) {
    for (const [key, button] of Object.entries(tabs)) button.setAttribute('aria-pressed', String(key === which));
    onTab(which);
  }
  tabs.board.addEventListener('click', () => showTab('board'));
  tabs.calendar.addEventListener('click', () => showTab('calendar'));

  return {
    showTab,
    setStatus(value) {
      status.textContent = STATUS_TEXT()[value] || '';
      status.classList.toggle(
        'error',
        ['error', 'offline', 'conflict', 'session', 'forbidden', 'rejected'].includes(value),
      );
    },
  };
}
