// The core of the Store: its state, events, reading, and replacing the whole board.
// The other modules of this folder add the operations (see ../store.js).

import { layoutHosting } from '../geometry.js';
import { normalize, normalizeVlans } from '../model.js';

/** @typedef {new (...args: any[]) => StoreBase} StoreClass what each module of this folder extends */

export class StoreBase {
  /**
   * @param {import('../types.js').Board} board
   * @param {{ example?: boolean }} [options]
   */
  constructor(board, { example = false } = {}) {
    /** @type {import('../types.js').Board} */
    this.state = board;
    this.example = example; // true while the built-in example is shown and untouched
    /** @type {import('../types.js').Selection | null} */
    this.selection = null;
    this.readOnly = false; // true for viewers: every change is refused
    /** @type {Map<string, import('../types.js').SubInfo>} child board id -> what the server says about it */
    this.subInfo = new Map();
    /** @type {{ id: string, name: string, node: string, canEdit: boolean } | null} board one level up (sub-project) */
    this.parent = null;
    /** @type {Map<string, import('../types.js').LiveStatus>} node id -> live status (scan feature) */
    this.liveStatus = new Map();
    this.monitoring = false; // set by the page when the scan feature is there: checks and live status

    // Set by the page (main.js) once the board is loaded; the tests leave them empty.
    /** @type {string | null} id of the board on the server */
    this.boardId = null;
    /** @type {{ api: import('../inventory-api.js').InventoryApi, dashboardUrl: string } | null} network boards */
    this.inventory = null;
    /** @type {((id: string, nodeId?: string) => string) | null} link to a board, or to one of its nodes */
    this.boardHref = null;
    /** @type {((ref: import('../types.js').NodeRef) => string) | null} link of a node's reference */
    this.refUrl = null;
    /** @type {string | null} node to show first instead of the whole board (opened with #node=<id>) */
    this.initialFocus = null;
    /** @type {((id: string) => Promise<void>) | null} double click on a sub-project node: open its board */
    this.openSub = null;

    layoutHosting(board.nodes); // embedded nodes (VMs in their server) get their place and size
    this._listeners = new Map();
    /** @type {Record<string, { list: object[], size: number, map: Map<string, any> }>} see _index() */
    this._indexes = {};
    this._history = [];
    this._pos = 0;
    this._lastKey = null;
    this._lastTime = 0;
    this._resetHistory();
  }

  // ---- events ----------------------------------------------------------

  /**
   * @param {string} event see ../store.js
   * @param {(payload?: any) => void} handler
   * @returns {() => void} unsubscribes
   */
  on(event, handler) {
    if (!this._listeners.has(event)) this._listeners.set(event, new Set());
    this._listeners.get(event).add(handler);
    return () => this._listeners.get(event).delete(handler);
  }

  /**
   * @param {string} event
   * @param {any} [payload]
   */
  emit(event, payload) {
    const handlers = this._listeners.get(event);
    if (handlers) for (const handler of [...handlers]) handler(payload);
  }

  // ---- reading ---------------------------------------------------------

  /**
   * @returns {import('../types.js').BoardNode[]}
   */
  get nodes() {
    return this.state.nodes;
  }

  /**
   * @returns {import('../types.js').Edge[]}
   */
  get edges() {
    return this.state.edges;
  }

  /**
   * @param {string} id
   * @returns {import('../types.js').BoardNode | null}
   */
  node(id) {
    return this._index('nodes').get(id) || null;
  }

  /**
   * Id -> item of `state[key]`, rebuilt only when that list was replaced or changed length (every change
   * either pushes or filters into a new list). node() and edge() run inside loops over the whole board.
   */
  /**
   * @template {'nodes' | 'edges'} K
   * @param {K} key
   * @returns {Map<string, import('../types.js').Board[K][number]>}
   */
  _index(key) {
    const list = this.state[key];
    const cached = this._indexes[key];
    if (cached && cached.list === list && cached.size === list.length) return cached.map;
    /** @type {Map<string, any>} */
    const map = new Map();
    for (const item of list) if (!map.has(item.id)) map.set(item.id, item); // like find(): the first one wins
    this._indexes[key] = { list, size: list.length, map };
    return map;
  }

  /**
   * @param {string} id
   * @returns {import('../types.js').Edge | null}
   */
  edge(id) {
    return this._index('edges').get(id) || null;
  }

  /**
   * Nodes linked to `id`: dir 'in' = nodes sending to it, 'out' = nodes it sends to.
   * @param {string} id
   * @param {'in' | 'out'} dir
   * @returns {import('../types.js').BoardNode[]}
   */
  neighbors(id, dir) {
    return this.state.edges
      .filter((e) => (dir === 'in' ? e.to === id : e.from === id))
      .map((e) => this.node(dir === 'in' ? e.from : e.to))
      .filter((n) => n !== null);
  }

  /** The board as saved to the server or exported to a file. */
  serialize() {
    const { kind, name, updated, nodes, edges, vlans, zones } = this.state;
    return { app: 'nodeatlas', version: 1, kind, name, updated, nodes, edges, vlans, zones };
  }

  // ---- replacing the whole board ---------------------------------------

  /**
   * @param {import('../types.js').Board} board
   */
  _setContent(board) {
    layoutHosting(board.nodes);
    this.state.name = board.name;
    this.state.nodes = board.nodes;
    this.state.edges = board.edges;
    this.state.vlans = board.vlans || [];
    this.state.zones = board.zones || [];
  }

  /**
   * Replace the board with data that comes from outside (server, first load).
   * Not an undo step and not saved again. `example` marks the built-in sample.
   * @param {any} raw
   * @param {{ example?: boolean, fit?: boolean }} [options]
   */
  load(raw, { example = false, fit = true } = {}) {
    const board = normalize(raw);
    this._setContent(board);
    this.state.updated = board.updated;
    this.example = example;
    this.selection = null;
    this._resetHistory();
    this.emit('select', null);
    this.emit('restore', { fit });
  }

  /**
   * Replace the board as an undoable change that gets saved (import, new, example).
   * @param {any} raw
   */
  replace(raw) {
    if (this.readOnly) return;
    const board = normalize(raw);
    this._setContent(board);
    this.selection = null;
    this.emit('select', null);
    this.emit('restore', { fit: true });
    this.commit('replace');
  }

  /**
   * @param {string} name
   */
  rename(name) {
    if (this.readOnly) return;
    this.state.name = name;
    this.emit('meta');
    this.commit('name');
  }

  /**
   * Replace the VLAN list; links pointing to a removed VLAN lose it.
   * @param {any[]} list
   */
  setVlans(list) {
    if (this.readOnly) return;
    this.state.vlans = normalizeVlans(list);
    const ids = new Set(this.state.vlans.map((v) => v.id));
    for (const e of this.state.edges) e.vlans = (e.vlans || []).filter((v) => ids.has(v));
    this.emit('edges');
    this.commit('vlans');
  }
}
