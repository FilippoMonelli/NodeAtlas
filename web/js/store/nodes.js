// Nodes: adding, editing, dragging one, deleting, ports.

import { descendantsOf, hasPorts, portCount, validSelfLink } from '../geometry.js';
import { newNode } from '../model.js';
import { isManaged } from '../config.js';

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Nodes = (Base) =>
  class extends Base {
    /**
     * @param {string} type a key of TYPES
     * @param {number} x
     * @param {number} y
     * @returns {import('../types.js').BoardNode | null} the new node (selected), null when read-only
     */
    addNode(type, x, y) {
      if (this.readOnly) return null;
      const node = newNode(type, x, y, this.state.nodes);
      this.state.nodes.push(node);
      this.emit('nodes');
      this.select({ kind: 'node', id: node.id });
      this.commit();
      return node;
    }

    /**
     * Change a node with `mutate(node)`. Pass a `key` for text input so edits merge into one undo step.
     * @param {string} id
     * @param {(node: import('../types.js').BoardNode) => void} mutate
     * @param {string | null} [key]
     */
    editNode(id, mutate, key = null) {
      if (this.readOnly) return;
      const node = this.node(id);
      if (!node) return;
      mutate(node);
      this.emit('node', { id });
      this.commit(key);
    }

    /**
     * Move a node during a drag. Call commit() when the drag ends.
     * @param {string} id
     * @param {number} x
     * @param {number} y
     */
    setPosition(id, x, y) {
      if (this.readOnly) return;
      const node = this.node(id);
      if (!node) return;
      const dx = x - node.x;
      const dy = y - node.y;
      node.x = x;
      node.y = y;
      // what it hosts travels with it
      const guests = descendantsOf(this.state.nodes, id);
      if (!guests.size) {
        this.emit('move', { id });
        return;
      }
      for (const gid of guests) {
        const guest = this.node(gid);
        if (guest) {
          guest.x += dx;
          guest.y += dy;
        }
      }
      this.emit('nodes-moved', { ids: [id, ...guests] });
    }

    /**
     * Delete the selected node (with its links) or the selected link. The ports and copies kept by the parent
     * board, and their links, stay (they are removed in the parent). Returns false when nothing was deleted
     * because of that.
     */
    deleteSelection() {
      if (this.readOnly) return true;
      const sel = this.selection;
      if (!sel) return true;
      if (sel.kind === 'node' && isManaged(this.node(sel.id))) return false;
      if (sel.kind === 'edge' && this.edge(sel.id)?.auto) return false;
      if (sel.kind === 'multi') {
        const gone = new Set(sel.ids.filter((id) => !isManaged(this.node(id))));
        if (!gone.size) return false;
        this.state.nodes = this.state.nodes.filter((n) => !gone.has(n.id));
        this._freeGuestsOf(gone);
        this.state.edges = this.state.edges.filter((e) => !gone.has(e.from) && !gone.has(e.to));
        this.emit('nodes');
      } else if (sel.kind === 'zone') {
        this.state.zones = this.state.zones.filter((z) => z.id !== sel.id);
        this.emit('zones');
      } else if (sel.kind === 'node') {
        this.state.nodes = this.state.nodes.filter((n) => n.id !== sel.id);
        this._freeGuestsOf(new Set([sel.id]));
        this.state.edges = this.state.edges.filter((e) => e.from !== sel.id && e.to !== sel.id);
        this.emit('nodes');
      } else {
        this.state.edges = this.state.edges.filter((e) => e.id !== sel.id);
        this.emit('edges');
      }
      this.selection = null;
      this.emit('select', null);
      this.commit();
      return true;
    }

    /**
     * The guests of a deleted host stay on the board, as free nodes where they were.
     * @param {Set<string>} gone ids of the deleted nodes
     */
    _freeGuestsOf(gone) {
      for (const node of this.state.nodes) if (node.host && gone.has(node.host)) delete node.host;
    }

    /**
     * Change the number of ports of a node. Links to ports that no longer exist move to the last port.
     * @param {string} id
     * @param {number} count
     */
    setPortCount(id, count) {
      const node = this.node(id);
      if (!node || !hasPorts(node) || this.readOnly) return;
      if (Math.round(Number(count)) === node.ports) return;
      node.ports = count;
      const max = portCount(node);
      node.ports = max;
      node.portLabels = Array.from({ length: max }, (_, i) => (node.portLabels && node.portLabels[i]) || '');
      for (const e of this.state.edges) {
        if (e.from === id && e.fp !== null && e.fp > max) e.fp = max;
        if (e.to === id && e.tp !== null && e.tp > max) e.tp = max;
      }
      // a patch cord between two ports of the panel cannot end on the same port twice
      this.state.edges = this.state.edges.filter((e) => e.from !== e.to || validSelfLink(node, e.fp, e.tp));
      if (node.exposed) node.exposed = node.exposed.filter((p) => p <= max);
      this.emit('node', { id });
      this.emit('edges');
      this.commit(`ports${id}`);
    }
  };
