// Copy, paste and duplicate (also between boards of the same kind: see keyboard.js).

import { descendantsOf } from '../geometry.js';
import { copyNodes, pasteNodes } from '../layout-ops.js';

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Clipboard = (Base) =>
  class extends Base {
    /**
     * Duplicate one node: the same as copying and pasting it (48 px off, no sub-project link). Returns the copy.
     * @param {string} id
     * @returns {import('../types.js').BoardNode | null}
     */
    duplicateNode(id) {
      if (this.readOnly || !this.node(id)) return null;
      this.select({ kind: 'node', id });
      if (!this.duplicateSelection()) return null;
      return this.node(this.selectedNodeIds[0]);
    }

    /**
     * Remember the selected nodes (and the links between them) for pasting. Returns the clip or null.
     * @returns {import('../types.js').Clip | null}
     */
    copySelection() {
      // copying a server copies what it hosts too
      const ids = new Set(this.selectedNodeIds);
      for (const id of [...ids]) for (const gid of descendantsOf(this.state.nodes, id)) ids.add(gid);
      const clip = copyNodes(this.state, [...ids]);
      if (clip) {
        this.clipboard = clip;
        this._pasteCount = 0;
      }
      return clip;
    }

    /**
     * Use a clip copied elsewhere (another board or tab) for the next paste.
     * @param {import('../types.js').Clip} clip
     */
    setClipboard(clip) {
      this.clipboard = clip;
      this._pasteCount = 0;
    }

    /**
     * Paste a clip (default: the last copy) a little off from the original and select the copies.
     * @param {import('../types.js').Clip | null} [clip]
     * @returns {boolean} whether something was pasted
     */
    paste(clip = this.clipboard) {
      if (this.readOnly || !clip || clip.kind !== this.state.kind) return false;
      this._pasteCount = (this._pasteCount || 0) + 1;
      const offset = 48 * this._pasteCount;
      const { nodes, edges } = pasteNodes(clip, offset, offset);
      this.state.nodes.push(...nodes);
      this.state.edges.push(...edges);
      this.emit('nodes');
      this.selectMany(nodes.map((n) => n.id));
      this.commit();
      return true;
    }

    duplicateSelection() {
      if (this.readOnly || !this.copySelection()) return false;
      return this.paste();
    }
  };
