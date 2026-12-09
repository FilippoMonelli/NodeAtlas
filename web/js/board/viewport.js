// Pan, zoom and fit for the board SVG. Pointer events cover mouse, pen and touch.

import { nodeSize } from '../geometry.js';
import { clamp } from '../util.js';

const MIN_ZOOM = 0.25;
const MAX_ZOOM = 2.5;
const GRID = 24;

export function createViewport({ svg, world, dotPattern, dot, getNodes }) {
  const view = { x: 40, y: 60, k: 1 }; // translate and scale of the world group

  function apply() {
    world.setAttribute('transform', `translate(${view.x} ${view.y}) scale(${view.k})`);
    // keep the dotted background in step with the world
    const cell = GRID * view.k;
    dotPattern.setAttribute('width', cell);
    dotPattern.setAttribute('height', cell);
    dotPattern.setAttribute('x', view.x - cell / 2);
    dotPattern.setAttribute('y', view.y - cell / 2);
    dot.setAttribute('cx', cell / 2);
    dot.setAttribute('cy', cell / 2);
    dot.setAttribute('r', Math.max(0.7, 1.1 * view.k));
  }

  /** Screen coordinates to board coordinates. */
  function toWorld(clientX, clientY) {
    const r = svg.getBoundingClientRect();
    return { x: (clientX - r.left - view.x) / view.k, y: (clientY - r.top - view.y) / view.k };
  }

  function zoomAt(clientX, clientY, factor) {
    const r = svg.getBoundingClientRect();
    const k = clamp(view.k * factor, MIN_ZOOM, MAX_ZOOM);
    const wx = (clientX - r.left - view.x) / view.k;
    const wy = (clientY - r.top - view.y) / view.k;
    view.x = clientX - r.left - wx * k;
    view.y = clientY - r.top - wy * k;
    view.k = k;
    apply();
  }

  function zoomBy(factor) {
    const r = svg.getBoundingClientRect();
    zoomAt(r.left + r.width / 2, r.top + r.height / 2, factor);
  }

  /** Zoom and pan so every node is visible. */
  function fit() {
    const r = svg.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const nodes = getNodes();
    if (!nodes.length) {
      Object.assign(view, { x: 80, y: 100, k: 1 });
      apply();
      return;
    }

    let x0 = Infinity,
      y0 = Infinity,
      x1 = -Infinity,
      y1 = -Infinity;
    for (const n of nodes) {
      x0 = Math.min(x0, n.x);
      y0 = Math.min(y0, n.y);
      const size = nodeSize(n);
      x1 = Math.max(x1, n.x + size.w + 6);
      y1 = Math.max(y1, n.y + size.h + 6);
    }
    const narrow = r.width <= 820;
    const top = narrow ? 80 : 40;
    const bottom = narrow ? 60 : 70;
    const left = narrow ? 24 : 130; // room for the palette
    const bw = x1 - x0;
    const bh = y1 - y0;
    const k = clamp(Math.min((r.width - left - 24) / bw, (r.height - top - bottom) / bh, 1.1), MIN_ZOOM, 1.1);
    view.k = k;
    view.x = left + (r.width - left - 24 - bw * k) / 2 - x0 * k;
    view.y = top + (r.height - top - bottom - bh * k) / 2 - y0 * k;
    apply();
  }

  /** Centre the board on a node, keeping the zoom level. */
  function focus(id) {
    const node = getNodes().find((n) => n.id === id);
    if (!node) return;
    const r = svg.getBoundingClientRect();
    const size = nodeSize(node);
    view.x = r.width / 2 - (node.x + size.w / 2) * view.k;
    view.y = r.height / 3 - (node.y + size.h / 2) * view.k;
    apply();
  }

  /**
   * Install drag-to-pan, pinch-to-zoom and the wheel.
   * `onBackgroundTap` runs when the empty background is clicked without dragging.
   */
  function installGestures({ onBackgroundTap, onShiftDown = null }) {
    const pointers = new Map();
    let pan = null;
    let pinch = null;

    svg.addEventListener('pointerdown', (e) => {
      if (e.target.closest && e.target.closest('.node, .edge-g')) return;
      if (e.shiftKey && onShiftDown && e.button === 0) {
        onShiftDown(e);
        return;
      } // Shift+drag: box selection
      try {
        svg.setPointerCapture(e.pointerId);
      } catch {
        /* not supported everywhere */
      }
      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

      if (pointers.size === 1) {
        pan = { startX: e.clientX, startY: e.clientY, viewX: view.x, viewY: view.y, moved: false };
      } else if (pointers.size === 2) {
        pan = null;
        const [a, b] = [...pointers.values()];
        const r = svg.getBoundingClientRect();
        const midX = (a.x + b.x) / 2;
        const midY = (a.y + b.y) / 2;
        pinch = {
          distance: Math.hypot(a.x - b.x, a.y - b.y) || 1,
          k: view.k,
          worldX: (midX - r.left - view.x) / view.k,
          worldY: (midY - r.top - view.y) / view.k,
        };
      }
    });

    svg.addEventListener('pointermove', (e) => {
      if (!pointers.has(e.pointerId)) return;
      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

      if (pinch && pointers.size === 2) {
        const [a, b] = [...pointers.values()];
        const r = svg.getBoundingClientRect();
        const k = clamp((pinch.k * Math.hypot(a.x - b.x, a.y - b.y)) / pinch.distance, MIN_ZOOM, MAX_ZOOM);
        view.k = k;
        view.x = (a.x + b.x) / 2 - r.left - pinch.worldX * k;
        view.y = (a.y + b.y) / 2 - r.top - pinch.worldY * k;
        apply();
      } else if (pan) {
        const dx = e.clientX - pan.startX;
        const dy = e.clientY - pan.startY;
        if (!pan.moved && Math.hypot(dx, dy) < 4) return;
        pan.moved = true;
        view.x = pan.viewX + dx;
        view.y = pan.viewY + dy;
        apply();
      }
    });

    function endPointer(e) {
      if (!pointers.has(e.pointerId)) return;
      pointers.delete(e.pointerId);
      if (pan && !pan.moved && pointers.size === 0 && e.type === 'pointerup') onBackgroundTap();
      if (pointers.size < 2) pinch = null;
      if (pointers.size === 0) pan = null;
    }
    svg.addEventListener('pointerup', endPointer);
    svg.addEventListener('pointercancel', endPointer);

    // Ctrl/Cmd + wheel (and trackpad pinch) zooms; a plain wheel scrolls the board.
    svg.addEventListener(
      'wheel',
      (e) => {
        e.preventDefault();
        if (e.ctrlKey || e.metaKey) {
          const speed = Math.abs(e.deltaY) > 40 ? 0.0015 : 0.01;
          zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * speed));
        } else {
          view.x -= e.deltaX;
          view.y -= e.deltaY;
          apply();
        }
      },
      { passive: false },
    );
  }

  return { view, apply, toWorld, zoomAt, zoomBy, fit, focus, installGestures };
}
