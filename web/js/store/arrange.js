// Several nodes at once: dragging them together, aligning, distributing.

import { descendantsOf } from '../geometry.js';
import { alignPositions, distributePositions } from '../layout-ops.js';

/** @typedef {{ id: string, x: number, y: number }[] & { _guests?: { id: string, x: number, y: number }[] }} Carried */

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Arrange = (Base) =>
  class extends Base {
    /**
     * Drag step for several nodes: `carried` is [{id, x, y}] at the start of the drag. The guests of the carried
     * hosts are added to it, as `_guests`, at the first step.
     * @param {Carried} carried
     * @param {number} dx
     * @param {number} dy
     */
    moveNodes(carried, dx, dy) {
      if (this.readOnly) return;
      // the guests of a carried host travel with it even when they are not selected
      if (!carried._guests) {
        const ids = new Set(carried.map((c) => c.id));
        carried._guests = [];
        for (const c of carried) {
          for (const gid of descendantsOf(this.state.nodes, c.id)) {
            const guest = this.node(gid);
            if (guest && !ids.has(gid)) {
              ids.add(gid);
              carried._guests.push({ id: gid, x: guest.x, y: guest.y });
            }
          }
        }
      }
      const all = [...carried, ...carried._guests];
      for (const c of all) {
        const node = this.node(c.id);
        if (node) {
          node.x = c.x + dx;
          node.y = c.y + dy;
        }
      }
      this.emit('nodes-moved', { ids: all.map((c) => c.id) });
    }

    /** @param {import('../layout-ops.js').Positions} positions */
    _applyPositions(positions) {
      /** @type {string[]} */
      const changed = [];
      for (const [id, p] of Object.entries(positions)) {
        const node = this.node(id);
        if (node && (node.x !== p.x || node.y !== p.y)) {
          node.x = p.x;
          node.y = p.y;
          changed.push(id);
        }
      }
      if (!changed.length) return false;
      this.emit('nodes-moved', { ids: changed });
      this.commit();
      return true;
    }

    /** @param {Parameters<typeof alignPositions>[1]} mode */
    alignSelection(mode) {
      if (this.readOnly) return false;
      const nodes = this.selectedNodeIds.map((id) => this.node(id)).filter((n) => n !== null);
      return this._applyPositions(alignPositions(nodes, mode));
    }

    /** @param {'x' | 'y'} axis */
    distributeSelection(axis) {
      if (this.readOnly) return false;
      const nodes = this.selectedNodeIds.map((id) => this.node(id)).filter((n) => n !== null);
      return this._applyPositions(distributePositions(nodes, axis));
    }
  };
