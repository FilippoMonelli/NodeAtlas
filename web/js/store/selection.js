// The selection: one node, link or zone, or several nodes.

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Selection = (Base) =>
  class extends Base {
    /**
     * @param {import('../types.js').Selection | null} selection
     */
    select(selection) {
      const current = this.selection;
      if (!current && !selection) return;
      /** @type {(a: import('../types.js').Selection) => string} */
      const key = (a) => (a.kind === 'multi' ? `multi:${a.ids.join()}` : `${a.kind}:${a.id}`);
      if (current && selection && key(current) === key(selection)) return;
      this.selection = selection;
      this.emit('select', selection);
    }

    _clearStaleSelection() {
      const sel = this.selection;
      if (!sel) return;
      if (sel.kind === 'multi') {
        const ids = sel.ids.filter((id) => this.node(id));
        if (ids.length !== sel.ids.length) {
          /** @type {import('../types.js').Selection | null} */
          const rest = ids.length > 1 ? { kind: 'multi', ids } : ids.length ? { kind: 'node', id: ids[0] } : null;
          this.selection = rest;
          this.emit('select', rest);
        }
        return;
      }
      const exists =
        sel.kind === 'node' ? this.node(sel.id) : sel.kind === 'zone' ? this.zone(sel.id) : this.edge(sel.id);
      if (!exists) {
        this.selection = null;
        this.emit('select', null);
      }
    }

    /** Ids of the selected nodes: one node, or all of a multiple selection. */
    get selectedNodeIds() {
      const sel = this.selection;
      if (!sel) return [];
      if (sel.kind === 'multi') return sel.ids;
      return sel.kind === 'node' ? [sel.id] : [];
    }

    /**
     * @param {string[]} ids
     */
    selectMany(ids) {
      const valid = [...new Set(ids)].filter((id) => this.node(id));
      if (valid.length > 1) this.select({ kind: 'multi', ids: valid });
      else if (valid.length === 1) this.select({ kind: 'node', id: valid[0] });
      else this.select(null);
    }

    /**
     * Add or remove one node from the selection (Shift+click).
     * @param {string} id
     */
    toggleSelected(id) {
      const ids = new Set(this.selectedNodeIds);
      if (ids.has(id)) ids.delete(id);
      else ids.add(id);
      this.selectMany([...ids]);
    }

    selectAll() {
      this.selectMany(this.state.nodes.map((n) => n.id));
    }
  };
