// Keyboard shortcuts. They never fire while the user is typing in a field.

import { parseClipboard } from './layout-ops.js';
import { t } from './i18n.js';

function isTyping(target) {
  if (!target || !target.tagName) return false;
  const tag = target.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable;
}

const CLIP_KEY = 'nodeatlas:clipboard';

/** The clipboard also lives in the browser storage so nodes can be pasted into another board. */
let lastSaved = '';

function saveClip(clip) {
  try {
    lastSaved = JSON.stringify(clip);
    localStorage.setItem(CLIP_KEY, lastSaved);
  } catch {
    /* storage unavailable */
  }
}

/** Clip stored by another board or tab (null when it is our own last copy or there is none). */
function foreignClip() {
  try {
    const text = localStorage.getItem(CLIP_KEY) || '';
    return text && text !== lastSaved ? { text, clip: parseClipboard(text) } : null;
  } catch {
    return null;
  }
}

/**
 * @param {object} options
 * @param {import('./store.js').Store} options.store
 * @param {() => boolean} options.isBoardVisible
 * @param {() => void} [options.focusSearch]
 * @param {(message: string) => void} [options.notify]
 */
export function installShortcuts({ store, isBoardVisible, focusSearch = () => {}, notify = () => {} }) {
  document.addEventListener('keydown', (event) => {
    const mod = event.ctrlKey || event.metaKey;
    const key = event.key.toLowerCase();

    if (mod && key === 'z' && !isTyping(event.target)) {
      event.preventDefault();
      if (event.shiftKey) store.redo();
      else store.undo();
    } else if (mod && key === 'y' && !isTyping(event.target)) {
      event.preventDefault();
      store.redo();
    } else if (mod && !isTyping(event.target) && isBoardVisible() && ['c', 'v', 'a', 'f'].includes(key)) {
      if (key === 'f') {
        event.preventDefault();
        focusSearch();
      } else if (key === 'a') {
        event.preventDefault();
        store.selectAll();
      } else if (key === 'c') {
        const clip = store.copySelection();
        if (clip) {
          event.preventDefault();
          saveClip(clip);
          notify(t('Copiati {n} nodi.', { n: clip.nodes.length }));
        }
      } else if (key === 'v' && !store.readOnly) {
        event.preventDefault();
        const foreign = foreignClip();
        if (foreign && foreign.clip) {
          store.setClipboard(foreign.clip); // copied in another board or tab
          lastSaved = foreign.text;
        }
        if (!store.paste())
          notify(
            store.clipboard
              ? t('Si può incollare solo in una lavagna dello stesso tipo.')
              : t('Niente da incollare: copia prima dei nodi con Ctrl+C.'),
          );
      }
    } else if (!mod && !isTyping(event.target) && isBoardVisible()) {
      if ((key === 'delete' || key === 'backspace') && store.selection) {
        event.preventDefault();
        if (!store.deleteSelection()) notify(t('Questo elemento viene dal progetto padre: si toglie da lì.'));
      } else if (key === '/') {
        event.preventDefault();
        focusSearch();
      } else if (key === 'escape') {
        store.select(null);
      }
    }
  });
}
