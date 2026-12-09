// Hosting: VMs, containers and services embedded in a server.

import { canEmbed as canEmbedIn, layoutHosting, nodeSize } from '../geometry.js';
import { newNode } from '../model.js';

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Hosting = (Base) =>
  class extends Base {
    /**
     * Whether node `id` can be embedded in `hostId`.
     * @param {string} id
     * @param {string} hostId
     */
    canEmbed(id, hostId) {
      return canEmbedIn(this.state.nodes, this.node(id), this.node(hostId));
    }

    /**
     * Embed node `id` in `hostId`, or make it free again (hostId null). A node made free from the inspector
     * (`beside`) is placed to the right of its old host; dropped with the mouse it stays where it was dropped.
     * @param {string} id
     * @param {string | null} hostId
     * @param {{ beside?: boolean }} [options]
     */
    setHost(id, hostId, { beside = false } = {}) {
      if (this.readOnly) return false;
      const node = this.node(id);
      if (!node) return false;
      if (hostId) {
        if (!this.canEmbed(id, hostId)) return false;
        node.host = hostId;
      } else {
        const old = node.host ? this.node(node.host) : null;
        delete node.host;
        if (beside && old) {
          // the outermost host: a node freed from a VM goes beside the physical server
          let top = old;
          let up = top.host ? this.node(top.host) : null;
          while (up) {
            top = up;
            up = top.host ? this.node(top.host) : null;
          }
          node.x = top.x + nodeSize(top).w + 48;
        }
      }
      layoutHosting(this.state.nodes);
      this.emit('nodes');
      this.commit();
      return true;
    }

    /**
     * A new VM, container or service inside `hostId`. Returns it (selected).
     * @param {string} hostId
     * @param {string} type
     * @returns {import('../types.js').BoardNode | null}
     */
    addEmbedded(hostId, type) {
      if (this.readOnly) return null;
      const host = this.node(hostId);
      if (!host) return null;
      const node = newNode(type, host.x, host.y + 100000, this.state.nodes); // last in the host
      node.host = hostId;
      if (!canEmbedIn(this.state.nodes, node, host)) return null;
      this.state.nodes.push(node);
      layoutHosting(this.state.nodes);
      this.emit('nodes');
      this.select({ kind: 'node', id: node.id });
      this.commit();
      return node;
    }

    /**
     * The nodes embedded directly in `id`, top to bottom.
     * @param {string} id
     * @returns {import('../types.js').BoardNode[]}
     */
    guestsOf(id) {
      return this.state.nodes.filter((n) => n.host === id).sort((a, b) => a.y - b.y);
    }
  };
