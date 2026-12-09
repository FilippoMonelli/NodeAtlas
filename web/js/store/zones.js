// Zones: coloured rectangles that group nodes and carry them when moved.

import { nodeSize } from '../geometry.js';
import { ZONE_MIN } from '../model.js';
import { uid } from '../util.js';
import { t } from '../i18n.js';

/**
 * @template {import('./base.js').StoreClass} B
 * @param {B} Base
 */
export const Zones = (Base) =>
  class extends Base {
    /**
     * @param {string} id
     * @returns {import('../types.js').Zone | null}
     */
    zone(id) {
      return (this.state.zones || []).find((z) => z.id === id) || null;
    }

    /**
     * Nodes whose centre lies inside the zone: they travel with it.
     * @param {string} id
     * @returns {import('../types.js').BoardNode[]}
     */
    nodesInZone(id) {
      const z = this.zone(id);
      if (!z) return [];
      return this.state.nodes.filter((n) => {
        const size = nodeSize(n);
        const cx = n.x + size.w / 2;
        const cy = n.y + size.h / 2;
        return cx >= z.x && cx <= z.x + z.w && cy >= z.y && cy <= z.y + z.h;
      });
    }

    /**
     * @param {number} x
     * @param {number} y
     * @returns {import('../types.js').Zone | null}
     */
    addZone(x, y) {
      if (this.readOnly) return null;
      const zones = this.state.zones;
      const zone = { id: uid('z'), name: t('Nuova zona'), x, y, w: 360, h: 240, ci: zones.length % 8 };
      zones.push(zone);
      this.emit('zones');
      this.select({ kind: 'zone', id: zone.id });
      this.commit();
      return zone;
    }

    /**
     * @param {string} id
     * @param {(zone: import('../types.js').Zone) => void} mutate
     * @param {string | null} [key]
     */
    editZone(id, mutate, key = null) {
      if (this.readOnly) return;
      const zone = this.zone(id);
      if (!zone) return;
      mutate(zone);
      zone.w = Math.max(ZONE_MIN.w, zone.w);
      zone.h = Math.max(ZONE_MIN.h, zone.h);
      this.emit('zones');
      this.commit(key);
    }

    /**
     * Drag step: put the zone at (x, y) and shift `carried` nodes by the same amount.
     * `carried` is [{ id, x, y }] with the positions at the start of the drag.
     * @param {string} id
     * @param {number} x
     * @param {number} y
     * @param {{ id: string, x: number, y: number }[]} carried
     * @param {{ x: number, y: number }} origin where the zone was at the start of the drag
     */
    moveZone(id, x, y, carried, origin) {
      if (this.readOnly) return;
      const zone = this.zone(id);
      if (!zone) return;
      const dx = x - origin.x;
      const dy = y - origin.y;
      zone.x = x;
      zone.y = y;
      for (const c of carried) {
        const node = this.node(c.id);
        if (node) {
          node.x = c.x + dx;
          node.y = c.y + dy;
        }
      }
      this.emit('zones');
      this.emit('nodes-moved', { ids: carried.map((c) => c.id) });
    }
  };
