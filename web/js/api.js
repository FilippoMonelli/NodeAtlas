// HTTP client for the server JSON API of the boards (boards/api.py). The other APIs extend it (inventory-api.js,
// and those of the optional features).

import { t } from './i18n.js';

export class ApiError extends Error {
  /**
   * @param {number} status HTTP status; 0 means the server could not be reached at all
   * @param {{ message?: string } & Record<string, any> | null} [detail] the server's `detail` (its message and more)
   */
  constructor(status, detail) {
    super((detail && detail.message) || `HTTP ${status}`);
    this.status = status;
    this.detail = detail || null;
  }
}

/** Django keeps the CSRF token in a cookie; unsafe requests must send it back in a header. */
function csrfToken() {
  const match = /(?:^|;\s*)csrftoken=([^;]+)/.exec(typeof document === 'undefined' ? '' : document.cookie || '');
  return match ? decodeURIComponent(match[1]) : '';
}

export class Api {
  /**
   * `base` comes from the server page (it knows the sub-path, if any).
   * `fetchImpl` can be replaced in tests.
   * @param {string} [base]
   * @param {typeof fetch} [fetchImpl]
   */
  constructor(base = '/api/boards/', fetchImpl = (input, init) => globalThis.fetch(input, init)) {
    this.base = base;
    this.fetch = fetchImpl;
  }

  /**
   * The answer's JSON (null for 204). Throws ApiError when the server refuses or cannot be reached.
   * @param {string} path relative to `base`
   * @param {Omit<RequestInit, 'headers'> & { headers?: Record<string, string> }} [options]
   * @returns {Promise<any>}
   */
  async _request(path, options = {}) {
    let response;
    try {
      /** @type {Record<string, string>} */
      const headers = { Accept: 'application/json', ...(options.headers || {}) };
      if (options.method && options.method !== 'GET') headers['X-CSRFToken'] = csrfToken();
      response = await this.fetch(this.base + path, { credentials: 'same-origin', ...options, headers });
    } catch {
      throw new ApiError(0, { message: t('Server non raggiungibile') });
    }
    if (response.status === 204) return null;

    let body = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    if (!response.ok) throw new ApiError(response.status, body && body.detail);
    return body;
  }

  /**
   * A request with a JSON body.
   * @param {string} path
   * @param {'POST' | 'PUT' | 'PATCH' | 'DELETE'} method
   * @param {object} [payload]
   */
  _json(path, method, payload) {
    return this._request(path, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    });
  }

  listBoards() {
    return this._request('');
  }

  /** @param {string} id */
  getBoard(id) {
    return this._request(`${encodeURIComponent(id)}/`);
  }

  /**
   * Status of the boards that the sub-project nodes of this board point to.
   * @param {string} id
   * @returns {Promise<Record<string, import('./types.js').SubInfo>>} board id -> status
   */
  async getSubprojects(id) {
    return (await this._request(`${encodeURIComponent(id)}/subprojects/`)).subprojects;
  }

  /**
   * Boards that can be used as a sub-project of this one (no cycles, not taken, accessible).
   * @param {string} id
   */
  async subprojectCandidates(id) {
    return (await this._request(`${encodeURIComponent(id)}/subproject-candidates/`)).boards;
  }

  /**
   * Create an empty board (the server makes the caller its owner).
   * @param {string} name
   * @param {import('./types.js').BoardKind} kind
   */
  createBoard(name, kind) {
    return this._json('', 'POST', { name, kind });
  }

  /** @param {string} id */
  listVersions(id) {
    return this._request(`${encodeURIComponent(id)}/versions/`);
  }

  /** @param {string} id @param {number} versionId */
  getVersion(id, versionId) {
    return this._request(`${encodeURIComponent(id)}/versions/${Number(versionId)}/`);
  }

  /** @param {string} id @param {number} versionId */
  restoreVersion(id, versionId) {
    return this._request(`${encodeURIComponent(id)}/versions/${Number(versionId)}/restore/`, { method: 'POST' });
  }

  /**
   * Save a board. `baseRev` is the revision the client last saw (0 for a new board).
   * @param {string} id
   * @param {object} data the board, as Store.serialize() gives it
   * @param {number} baseRev
   */
  putBoard(id, data, baseRev) {
    return this._json(`${encodeURIComponent(id)}/`, 'PUT', { data, base_rev: baseRev });
  }
}
