// Link geometry: the curve between two nodes, or between two ports of one patch panel.

import { baseHeight, nodeSize, portAnchor } from '../geometry.js';

/**
 * Cubic curve between two nodes. Nodes side by side connect right edge to left
 * edge; stacked nodes connect bottom to top. When an end is plugged into a port
 * (`pa` / `pb`, 1-based) the curve starts at the port: it runs under the node body,
 * which is drawn on top of the links. Also returns the curve midpoint.
 */
export function route(a, b, pa = null, pb = null) {
  if (a.id === b.id) {
    const loop = selfRoute(a, pa, pb);
    if (loop) return loop;
  }
  const sa = nodeSize(a);
  const sb = nodeSize(b);
  // vertical middle of the node itself (a host that grew to show its guests keeps its links where they were)
  const ax = a.x + sa.w / 2;
  const ay = a.y + baseHeight(a) / 2;
  const bx = b.x + sb.w / 2;
  const by = b.y + baseHeight(b) / 2;
  const dx = bx - ax;
  const dy = by - ay;
  let p1, p2, c1, c2, k;

  if (Math.abs(dx) >= ((sa.w + sb.w) / 2) * 0.75) {
    if (dx >= 0) {
      p1 = { x: a.x + sa.w, y: ay };
      p2 = { x: b.x, y: by };
      k = Math.max(50, (p2.x - p1.x) / 2);
      c1 = { x: p1.x + k, y: p1.y };
      c2 = { x: p2.x - k, y: p2.y };
    } else {
      p1 = { x: a.x, y: ay };
      p2 = { x: b.x + sb.w, y: by };
      k = Math.max(50, (p1.x - p2.x) / 2);
      c1 = { x: p1.x - k, y: p1.y };
      c2 = { x: p2.x + k, y: p2.y };
    }
  } else if (dy >= 0) {
    p1 = { x: ax, y: a.y + sa.h };
    p2 = { x: bx, y: b.y };
    k = Math.max(40, (p2.y - p1.y) / 2);
    c1 = { x: p1.x, y: p1.y + k };
    c2 = { x: p2.x, y: p2.y - k };
  } else {
    p1 = { x: ax, y: a.y };
    p2 = { x: bx, y: b.y + sb.h };
    k = Math.max(40, (p1.y - p2.y) / 2);
    c1 = { x: p1.x, y: p1.y - k };
    c2 = { x: p2.x, y: p2.y + k };
  }

  // Start / end at the port, keeping the direction the curve leaves the node in.
  const anchorA = portAnchor(a, pa);
  if (anchorA) {
    c1 = { x: c1.x + (anchorA.x - p1.x), y: c1.y + (anchorA.y - p1.y) };
    p1 = anchorA;
  }
  const anchorB = portAnchor(b, pb);
  if (anchorB) {
    c2 = { x: c2.x + (anchorB.x - p2.x), y: c2.y + (anchorB.y - p2.y) };
    p2 = anchorB;
  }

  return {
    p1,
    p2,
    c1,
    c2,
    midX: (p1.x + 3 * c1.x + 3 * c2.x + p2.x) / 8,
    midY: (p1.y + 3 * c1.y + 3 * c2.y + p2.y) / 8,
  };
}

/**
 * A patch cord between two ports of the same node: a loop that leaves the first port, dips below the node
 * and comes back into the second one. Ports further apart get a deeper loop, so cords do not overlap.
 */
function selfRoute(node, pa, pb) {
  const p1 = portAnchor(node, pa);
  const p2 = portAnchor(node, pb);
  if (!p1 || !p2) return null;
  const bottom = node.y + nodeSize(node).h;
  const depth =
    bottom - Math.max(p1.y, p2.y) + 28 + Math.min(80, Math.abs(p1.x - p2.x) * 0.2 + Math.abs(p1.y - p2.y) * 0.5);
  const c1 = { x: p1.x, y: p1.y + depth + (p2.y - p1.y > 0 ? p2.y - p1.y : 0) };
  const c2 = { x: p2.x, y: p2.y + depth + (p1.y - p2.y > 0 ? p1.y - p2.y : 0) };
  return {
    p1,
    p2,
    c1,
    c2,
    midX: (p1.x + 3 * c1.x + 3 * c2.x + p2.x) / 8,
    midY: (p1.y + 3 * c1.y + 3 * c2.y + p2.y) / 8,
  };
}
