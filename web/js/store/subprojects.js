// Sub-projects: nodes that stand for another board.

import { portCount } from '../geometry.js';

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Subprojects = (Base) =>
  class extends Base {
    /**
     * Status of the boards that sub-project nodes point to (from the server).
     * @param {Record<string, import('../types.js').SubInfo> | null} map board id -> status
     */
    setSubInfo(map) {
      this.subInfo = new Map(Object.entries(map || {}));
      this.emit('nodes');
    }

    /**
     * Remember one child, e.g. right after choosing it, before the server has seen the link.
     * @param {string} boardId
     * @param {import('../types.js').SubInfo} info
     */
    addSubInfo(boardId, info) {
      this.subInfo.set(boardId, info);
      this.emit('nodes');
    }

    /**
     * Show port `port` of a sub-project node inside the sub-project (or stop showing it).
     * @param {string} id
     * @param {number} port
     * @param {boolean} on
     */
    setExposed(id, port, on) {
      this.editNode(id, (n) => {
        const ports = new Set(n.exposed || []);
        if (on) ports.add(port);
        else ports.delete(port);
        n.exposed = [...ports].filter((p) => p >= 1 && p <= portCount(n)).sort((a, b) => a - b);
      });
    }

    /** Does the board have a node that points to another board? */
    get hasSubprojects() {
      return this.state.nodes.some((n) => n.type === 'subproject' && n.sub);
    }
  };
