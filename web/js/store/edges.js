// Links between nodes (and between two ports of one patch panel).

import { firstFreePort, hasPorts, validSelfLink } from '../geometry.js';
import { uid } from '../util.js';

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Edges = (Base) =>
  class extends Base {
    /**
     * Link two nodes (optionally on given ports). Returns the existing link if there already is one.
     * A node links to itself only when it is a patch panel and two different ports are given.
     * @param {string} from
     * @param {string} to
     * @param {number | null} [fp]
     * @param {number | null} [tp]
     * @returns {import('../types.js').Edge | null}
     */
    addEdge(from, to, fp = null, tp = null) {
      if (this.readOnly) return null;
      const a = this.node(from);
      const b = this.node(to);
      if (!a || !b) return null;
      if (from === to) {
        if (!validSelfLink(a, fp, tp)) return null;
        const same = this.state.edges.find(
          (e) => e.from === from && e.to === from && ((e.fp === fp && e.tp === tp) || (e.fp === tp && e.tp === fp)),
        );
        if (same) return same;
      }
      // Nodes with ports get the first free port unless one was chosen.
      if (hasPorts(a) && !fp) fp = firstFreePort(a, this.state.edges);
      if (hasPorts(b) && !tp) tp = firstFreePort(b, this.state.edges);
      fp = hasPorts(a) ? fp : null;
      tp = hasPorts(b) ? tp : null;
      const existing = this.state.edges.find((e) => e.from === from && e.to === to && e.fp === fp && e.tp === tp);
      if (existing) return existing;
      const edge = { id: uid('e'), from, to, fp, tp, label: '', note: '', vlans: [] };
      this.state.edges.push(edge);
      this.emit('edges');
      this.commit();
      return edge;
    }

    /**
     * @param {string} id
     */
    removeEdge(id) {
      if (this.readOnly) return;
      if (this.edge(id)?.auto) return; // kept by the parent board
      this.state.edges = this.state.edges.filter((e) => e.id !== id);
      this.emit('edges');
      if (this.selection && this.selection.kind === 'edge' && this.selection.id === id) {
        this.selection = null;
        this.emit('select', null);
      }
      this.commit();
    }

    /**
     * @param {string} id
     * @param {(edge: import('../types.js').Edge) => void} mutate
     * @param {string | null} [key]
     */
    editEdge(id, mutate, key = null) {
      if (this.readOnly) return;
      const edge = this.edge(id);
      if (!edge) return;
      mutate(edge);
      this.emit('edges');
      this.commit(key);
    }

    /**
     * @param {string} id
     */
    reverseEdge(id) {
      this.editEdge(id, (e) => {
        [e.from, e.to] = [e.to, e.from];
        [e.fp, e.tp] = [e.tp, e.fp];
      });
    }
  };
