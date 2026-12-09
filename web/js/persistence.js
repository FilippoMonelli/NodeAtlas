// Saves the board to the server automatically and handles save conflicts.
//
// Status values passed to onStatus:
//   ready     nothing to save yet          saved     everything is on the server
//   pending   changes waiting to be sent   saving    request in flight
//   error     save failed, retrying        offline   server unreachable at startup
//   conflict  someone else saved first (revision mismatch)
//   rejected  the server refuses this content (422, with its message); the next edit tries again
//   session   login expired          forbidden  no permission to save

import { normalize } from './model.js';

const REQUEST_TIMEOUT_MS = 8000;

/** The board in a GET answer. A new board has empty data: it takes its name from the server record. */
function boardFrom(response) {
  return normalize({ name: response.name, ...response.data, kind: response.kind });
}

/**
 * Read the board from the server before the UI starts.
 * Returns { board, rev, status }. `board` is null when it could not be loaded (see `error`).
 */
export async function fetchInitial(api, boardId) {
  try {
    const response = await withTimeout(api.getBoard(boardId), REQUEST_TIMEOUT_MS);
    return { board: boardFrom(response), rev: response.rev, status: 'saved', ancestors: response.ancestors || [] };
  } catch (error) {
    return { board: null, rev: 0, status: 'offline', error };
  }
}

function withTimeout(promise, ms) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('timeout')), ms);
    promise.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error) => {
        clearTimeout(timer);
        reject(error);
      },
    );
  });
}

/** @typedef {'ready' | 'pending' | 'saving' | 'saved' | 'error' | 'offline' | 'conflict' | 'rejected' | 'session' | 'forbidden'} SaveStatus */

export class Persistence {
  /**
   * @param {import('./store.js').Store} store
   * @param {import('./api.js').Api} api
   * @param {object} options
   * @param {string} options.boardId
   * @param {number} [options.rev] server revision of the loaded board
   * @param {(status: SaveStatus, detail?: string) => void} [options.onStatus]
   * @param {number} [options.debounceMs]
   * @param {number} [options.retryMs]
   */
  constructor(store, api, { boardId, rev = 0, onStatus = () => {}, debounceMs = 800, retryMs = 5000 }) {
    this.store = store;
    this.api = api;
    this.boardId = boardId;
    this.rev = rev; // server revision this client is based on
    this.onStatus = onStatus;
    this.debounceMs = debounceMs;
    this.retryMs = retryMs;

    this.dirty = false;
    this.saving = false;
    this.saveAgain = false;
    this.conflict = false;
    this._timer = null;
  }

  /** Start listening for changes. */
  start() {
    this.store.on('commit', () => this.markDirty());
    if (typeof window !== 'undefined') {
      window.addEventListener('beforeunload', (event) => {
        if (this.dirty || this.saving) {
          event.preventDefault();
          event.returnValue = '';
        }
      });
    }
  }

  markDirty() {
    this.dirty = true;
    if (this.conflict) return; // wait for the user to choose
    this.onStatus('pending');
    clearTimeout(this._timer);
    this._timer = setTimeout(() => this.flush(), this.debounceMs);
  }

  /** Send the board to the server now. */
  async flush() {
    if (!this.dirty || this.conflict) return;
    if (this.saving) {
      this.saveAgain = true;
      return;
    }

    this.saving = true;
    this.dirty = false;
    this.onStatus('saving');

    try {
      const saved = await this.api.putBoard(this.boardId, this.store.serialize(), this.rev);
      this.rev = saved.rev;
      this.saving = false;
      this.onStatus(this.dirty ? 'pending' : 'saved');
      if (this.saveAgain) {
        this.saveAgain = false;
        if (this.dirty) this.flush();
      }
    } catch (error) {
      this.saving = false;
      this.saveAgain = false;
      this.dirty = true;
      if (error && error.status === 409) {
        this.conflict = true;
        this.serverRev = error.detail && error.detail.rev;
        this.onStatus('conflict');
      } else if (error && error.status === 422) {
        // The server refuses this content (e.g. a sub-project that would make a cycle). Retrying cannot help;
        // the next edit tries again.
        this.onStatus('rejected', error.message);
      } else if (error && (error.status === 401 || error.status === 403)) {
        // Nothing to retry: the session expired or the permissions changed.
        this.onStatus(error.status === 401 ? 'session' : 'forbidden');
      } else {
        this.onStatus('error');
        clearTimeout(this._timer);
        this._timer = setTimeout(() => this.flush(), this.retryMs);
      }
    }
  }

  /** Conflict resolution 1: drop local changes and show the server version. */
  async reloadFromServer() {
    const response = await this.api.getBoard(this.boardId);
    this.rev = response.rev;
    this.dirty = false;
    this.conflict = false;
    this.store.load(boardFrom(response), { fit: false });
    this.onStatus('saved');
  }

  /** Conflict resolution 2: keep local changes and replace the server version. */
  async overwrite() {
    this.conflict = false;
    if (typeof this.serverRev === 'number') this.rev = this.serverRev;
    this.dirty = true;
    await this.flush();
  }
}
