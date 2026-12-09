// Where to put nodes added in bulk (from a scan, an import...). Pure functions.

import { H, W } from './config.js';
import { nodeSize } from './geometry.js';

const GAP_X = 40;
const GAP_Y = 32;
const PER_ROW = 4;

/**
 * Positions for `count` new nodes: a grid of PER_ROW columns just below everything already on the board
 * (so they never land on top of existing nodes), aligned to the left edge of the content.
 * @param {import('./types.js').BoardNode[] | null | undefined} existing
 * @param {number} count
 * @returns {{ x: number, y: number }[]}
 */
export function gridBelow(existing, count) {
  const nodes = existing || [];
  const left = nodes.length ? Math.min(...nodes.map((n) => n.x)) : 40;
  const bottom = nodes.length ? Math.max(...nodes.map((n) => n.y + nodeSize(n).h)) + 56 : 40;
  const x0 = Math.round(left / 8) * 8;
  const y0 = Math.round(bottom / 8) * 8;
  return Array.from({ length: count }, (_, i) => ({
    x: x0 + (i % PER_ROW) * (W + GAP_X),
    y: y0 + Math.floor(i / PER_ROW) * (H + GAP_Y),
  }));
}
