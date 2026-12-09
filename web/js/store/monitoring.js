// Live status of the monitored nodes, and the devices a network scan found (scan feature).

import { isMonitorable } from '../config.js';
import { newNode, normalizeMonitor } from '../model.js';
import { gridBelow } from '../placement.js';

/**
 * A device to add, as the scan panel describes it.
 * @typedef {object} DeviceSpec
 * @property {string} type
 * @property {string} [name]
 * @property {Record<string, string>} [fields]
 * @property {string} [notes]
 * @property {{ k: unknown, v: unknown }[]} [custom]
 * @property {unknown} [monitor]
 */

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Monitoring = (Base) =>
  class extends Base {
    /**
     * Replace the live status of the nodes (from the server; never saved with the board).
     * @param {Record<string, import('../types.js').LiveStatus> | null} nodes node id -> status
     */
    setLiveStatus(nodes) {
      this.liveStatus = new Map(Object.entries(nodes || {}));
      this.emit('status');
    }

    /**
     * Add the devices found by a network scan as nodes, in a single undo step.
     * `specs` come from the scan's device review. Returns the new nodes, in the same order.
     * @param {DeviceSpec[]} specs
     * @returns {import('../types.js').BoardNode[]}
     */
    addDiscovered(specs) {
      if (this.readOnly || !specs.length) return [];
      const spots = gridBelow(this.state.nodes, specs.length);
      const created = specs.map((spec, i) => {
        const node = newNode(spec.type, spots[i].x, spots[i].y, this.state.nodes);
        node.name = spec.name || node.name;
        node.fields = { ...node.fields, ...(spec.fields || {}) };
        node.notes = spec.notes || '';
        node.custom = (spec.custom || []).map((/** @type {{ k: unknown, v: unknown }} */ c) => ({
          k: String(c.k),
          v: String(c.v),
        }));
        const monitor = normalizeMonitor(spec.monitor);
        if (monitor && isMonitorable(node.type)) node.monitor = monitor;
        this.state.nodes.push(node);
        return node;
      });
      this.emit('nodes');
      this.selectMany(created.map((n) => n.id));
      this.commit('discovered');
      return created;
    }
  };
