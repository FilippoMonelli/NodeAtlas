// Undo and redo: snapshots of the board, and commit(), which records one and asks to save.

import { layoutHosting } from '../geometry.js';
import { normalize } from '../model.js';

const MAX_HISTORY = 100;
const COALESCE_MS = 1500;

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const History = (Base) =>
  class extends Base {
    get canUndo() {
      return this._pos > 0;
    }

    get canRedo() {
      return this._pos < this._history.length - 1;
    }

    _snapshot() {
      const { name, nodes, edges, vlans, zones } = this.state;
      return JSON.stringify({ name, nodes, edges, vlans, zones });
    }

    _resetHistory() {
      this._history = [this._snapshot()];
      this._pos = 0;
      this._lastKey = null;
    }

    /**
     * Record the current state as an undo step and tell listeners to save.
     * Consecutive commits with the same `key` within 1.5 s share one undo step,
     * so typing in a text field does not create one step per letter.
     * @param {string | null} [key] changes with the same key in a short time are one undo step
     */
    commit(key = null) {
      // a guest added, removed, renamed or moved changes where the others go and how tall the host is
      const changed = layoutHosting(this.state.nodes);
      if (changed.size) this.emit('nodes');
      const now = Date.now();
      const snapshot = this._snapshot();
      const canMerge =
        key &&
        key === this._lastKey &&
        now - this._lastTime < COALESCE_MS &&
        this._pos === this._history.length - 1 &&
        this._pos > 0;

      if (canMerge) {
        this._history[this._pos] = snapshot;
      } else {
        this._history = this._history.slice(0, this._pos + 1);
        this._history.push(snapshot);
        this._pos = this._history.length - 1;
        if (this._history.length > MAX_HISTORY) {
          this._history.shift();
          this._pos -= 1;
        }
      }
      this._lastKey = key;
      this._lastTime = now;
      this.state.updated = new Date(now).toISOString();
      this.example = false;
      this.emit('commit', { key });
    }

    undo() {
      if (this.readOnly) return;
      if (!this.canUndo) return;
      this._pos -= 1;
      this._applySnapshot(this._history[this._pos]);
    }

    redo() {
      if (this.readOnly) return;
      if (!this.canRedo) return;
      this._pos += 1;
      this._applySnapshot(this._history[this._pos]);
    }

    /** @param {string} text a snapshot (_snapshot) */
    _applySnapshot(text) {
      const board = normalize(JSON.parse(text));
      this._lastKey = null;
      this._setContent(board);
      this.state.updated = new Date().toISOString();
      this._clearStaleSelection();
      this.emit('restore', { fit: false });
      this.emit('commit', { key: 'history' });
    }
  };
