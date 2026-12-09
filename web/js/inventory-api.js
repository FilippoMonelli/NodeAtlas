// HTTP client for the inventory API (inventory/api.py): used by the editor's "Inventory" section,
// the dashboard and the kiosk view.

import { Api } from './api.js';

/**
 * Query string from the values that are set; a list adds the key once per item.
 * @param {Record<string, unknown> | null | undefined} params
 */
const q = (params) => {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params || {})) {
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined && item !== null && item !== '') search.append(key, String(item));
    }
  }
  const text = search.toString();
  return text ? `?${text}` : '';
};

export class InventoryApi extends Api {
  /**
   * @param {string} [base]
   * @param {typeof fetch} [fetchImpl] replaced in tests
   */
  constructor(base = '/api/inventory/', fetchImpl) {
    super(base, fetchImpl);
  }

  boards() {
    return this._request('boards/');
  }

  /** @param {string} [board] one board, or '' for all */
  summary(board = '') {
    return this._request(`summary/${q({ board })}`);
  }

  /** @param {string} board */
  map(board) {
    return this._request(`map/${q({ board })}`);
  }

  /**
   * Newest first. `after` / `before`: event ids, for the new ones or the next page.
   * @param {{ board?: string, kind?: string | string[], asset?: number, after?: number, before?: number, limit?: number }} [params]
   */
  events(params = {}) {
    return this._request(`events/${q(params)}`);
  }

  /**
   * @param {{ board?: string, node?: string, site?: string, kind?: string[], state?: string[], q?: string, tag?: string }} [params]
   */
  assets(params = {}) {
    return this._request(`assets/${q(params)}`);
  }

  /** @param {number} id */
  asset(id) {
    return this._request(`assets/${Number(id)}/`);
  }

  /** @param {number} id @param {number} [hours] */
  history(id, hours = 24) {
    return this._request(`assets/${Number(id)}/history/${q({ hours })}`);
  }

  /** @param {object} payload */
  createAsset(payload) {
    return this._json('assets/', 'POST', payload);
  }

  /** @param {number} id @param {object} changes */
  updateAsset(id, changes) {
    return this._json(`assets/${Number(id)}/`, 'PATCH', changes);
  }

  /** @param {number} id */
  deleteAsset(id) {
    return this._request(`assets/${Number(id)}/`, { method: 'DELETE' });
  }

  /** @param {number} source @param {number} target @param {string} [kind] */
  addRelation(source, target, kind = 'depends_on') {
    return this._json('relations/', 'POST', { source, target, kind });
  }

  /** @param {number} id */
  deleteRelation(id) {
    return this._request(`relations/${Number(id)}/`, { method: 'DELETE' });
  }

  /** @param {string} [board] @param {string[]} [state] */
  discovered(board = '', state = []) {
    return this._request(`discovered/${q({ board, state })}`);
  }

  /** @param {number} itemId @param {string} state */
  decide(itemId, state) {
    return this._json(`discovered/${Number(itemId)}/`, 'PATCH', { state });
  }
}

/** Labels of the states and kinds, shared by the editor, the dashboard and the kiosk. */
export const STATE_CLASSES = ['up', 'degraded', 'down', 'unknown', 'unmonitored'];
