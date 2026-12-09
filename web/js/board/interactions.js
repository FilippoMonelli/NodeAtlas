// Dragging nodes and drawing links between them.

import { sv } from '../dom.js';
import { EMBEDDABLE, baseHeight, canLinkToItself, descendantsOf, hasPorts, nodeSize, portAnchor } from '../geometry.js';
import { snap } from '../util.js';
import { ZONE_MIN } from '../model.js';

export function createInteractions({ store, viewport, renderer, layerOver }) {
  /** Pointer down on a node: select it, then either drag it or start a link from its handle. */
  function onNodeDown(event, id) {
    if (event.button !== undefined && event.button !== 0) return;
    const node = store.node(id);
    if (!node) return;

    if (event.target.closest && event.target.closest('.ref-badge') && node.ref && store.refUrl) {
      event.stopPropagation();
      event.preventDefault();
      window.location.assign(store.refUrl(node.ref));
      return;
    }

    if (event.target.classList && event.target.classList.contains('handle')) {
      startLink(event, node, null);
      return;
    }
    // a port is both a click target and the start of a link
    const portEl = event.target.closest ? event.target.closest('.port') : null;
    if (portEl && hasPorts(node) && event.type === 'pointerdown') {
      startLink(event, node, Number(portEl.getAttribute('data-port')));
      return;
    }

    event.stopPropagation();
    event.preventDefault();

    // Shift (or Ctrl/Cmd) + click adds or removes a node from the selection.
    if ((event.shiftKey || event.ctrlKey || event.metaKey) && event.type === 'pointerdown') {
      store.toggleSelected(id);
      return;
    }

    // Dragging one of several selected nodes moves them all.
    const group =
      store.selection && store.selection.kind === 'multi' && store.selection.ids.includes(id)
        ? store.selection.ids
        : null;
    if (!group) store.select({ kind: 'node', id });
    if (event.clientX === undefined || event.type === 'keydown') return;

    const start = viewport.toWorld(event.clientX, event.clientY);
    const originX = node.x;
    const originY = node.y;
    const carried = group
      ? group
          .map((gid) => store.node(gid))
          .filter(Boolean)
          .map((n) => ({ id: n.id, x: n.x, y: n.y }))
      : null;
    let moved = false;
    // A VM, container or service (or a virtual server) dropped on a server goes inside it; dragged out of its
    // host, it becomes a free node again.
    const embeddable = !carried && !store.readOnly && EMBEDDABLE.has(node.type);
    const dragged = embeddable ? [id, ...descendantsOf(store.nodes, id)] : [];
    let hostTarget = null;
    let last = start;

    function hostUnder(e) {
      const under = document.elementFromPoint(e.clientX, e.clientY);
      const el = under && under.closest ? under.closest('.node') : null;
      const target = el ? el.getAttribute('data-id') : null;
      return target && store.canEmbed(id, target) ? target : null;
    }

    function onMove(e) {
      const p = viewport.toWorld(e.clientX, e.clientY);
      last = p;
      const dx = p.x - start.x;
      const dy = p.y - start.y;
      if (!moved && Math.hypot(dx, dy) * viewport.view.k < 4) return; // ignore tiny jitters
      if (!moved) renderer.setDragging(dragged); // let the pointer see what is below (kept across redraws)
      moved = true;
      if (carried) store.moveNodes(carried, snap(dx), snap(dy));
      else store.setPosition(id, snap(originX + dx), snap(originY + dy));
      if (embeddable) {
        const next = hostUnder(e);
        if (next !== hostTarget) {
          hostTarget = next;
          renderer.setDropTarget(next);
        }
      }
    }

    function onUp() {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onUp);
      renderer.setDragging([]);
      if (embeddable && moved) {
        renderer.setDropTarget(null);
        const current = store.node(id);
        if (hostTarget && hostTarget !== current.host) {
          store.setHost(id, hostTarget);
          return;
        }
        const host = current.host ? store.node(current.host) : null;
        const size = host ? nodeSize(host) : null;
        const inside =
          host && last.x >= host.x && last.x <= host.x + size.w && last.y >= host.y && last.y <= host.y + size.h;
        if (!hostTarget && host && !inside) {
          store.setHost(id, null);
          return;
        } // out of its host: free again
        // still inside its host: the guests are just put in the new order (store.commit lays them out)
      }
      if (moved) store.commit(`drag${id}`);
      else if (group) store.select({ kind: 'node', id }); // a plain click on a member narrows the selection to it
    }

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onUp);
  }

  /**
   * Drag from a node's handle or one of its ports onto another node (or one of its ports).
   * `fromPort` is null when the link starts at the handle.
   */
  function startLink(event, from, fromPort) {
    event.stopPropagation();
    event.preventDefault();
    store.select({ kind: 'node', id: from.id });

    const rubberBand = sv('path', { class: 'conn' });
    layerOver.append(rubberBand);
    let target = null;
    let targetPort = null;

    // where the dashed line starts: the port, or the handle on the right edge
    const anchor = portAnchor(from, fromPort);
    const size = nodeSize(from);
    const x0 = anchor ? anchor.x : from.x + size.w;
    const y0 = anchor ? anchor.y : from.y + baseHeight(from) / 2;
    const reach = anchor ? 0 : 50;

    function update(e) {
      const p = viewport.toWorld(e.clientX, e.clientY);
      rubberBand.setAttribute('d', `M${x0} ${y0}C${x0 + reach} ${y0} ${p.x - 50} ${p.y} ${p.x} ${p.y}`);

      const under = document.elementFromPoint(e.clientX, e.clientY);
      const nodeEl = under && under.closest ? under.closest('.node') : null;
      const id = nodeEl ? nodeEl.getAttribute('data-id') : null;
      const portEl = under && under.closest ? under.closest('.port') : null;
      const overPort = portEl ? Number(portEl.getAttribute('data-port')) : null;
      // the same node only on another of its own ports (patch panels)
      const self = id === from.id && canLinkToItself(from) && fromPort && overPort && overPort !== fromPort;
      const next = id && (id !== from.id || self) ? id : null;
      const nextPort = next ? overPort : null;
      if (next !== target || nextPort !== targetPort) {
        target = next;
        targetPort = nextPort;
        renderer.setDropTarget(target, targetPort);
      }
    }
    function finish(connect) {
      window.removeEventListener('pointermove', update);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onCancel);
      rubberBand.remove();
      renderer.setDropTarget(null);
      if (connect && target) {
        const edge = store.addEdge(from.id, target, fromPort, targetPort);
        if (edge) store.select({ kind: 'edge', id: edge.id });
      }
    }
    const onUp = () => finish(true);
    const onCancel = () => finish(false);

    update(event);
    window.addEventListener('pointermove', update);
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onCancel);
  }

  /** Drag a zone by its title bar or border: the nodes inside travel with it. */
  function onZoneDown(event, id) {
    if (event.button !== undefined && event.button !== 0) return;
    const zone = store.zone(id);
    if (!zone) return;
    event.preventDefault();
    store.select({ kind: 'zone', id });
    if (store.readOnly) return;
    const start = viewport.toWorld(event.clientX, event.clientY);
    const origin = { x: zone.x, y: zone.y };
    const carried = store.nodesInZone(id).map((n) => ({ id: n.id, x: n.x, y: n.y }));
    let moved = false;
    drag(
      (e) => {
        const p = viewport.toWorld(e.clientX, e.clientY);
        const dx = p.x - start.x;
        const dy = p.y - start.y;
        if (!moved && Math.hypot(dx, dy) * viewport.view.k < 4) return;
        moved = true;
        store.moveZone(id, snap(origin.x + dx), snap(origin.y + dy), carried, origin);
      },
      () => {
        if (moved) store.commit(`zdrag${id}`);
      },
    );
  }

  function onZoneResize(event, id) {
    if (event.button !== undefined && event.button !== 0) return;
    const zone = store.zone(id);
    if (!zone) return;
    event.preventDefault();
    store.select({ kind: 'zone', id });
    if (store.readOnly) return;
    const start = viewport.toWorld(event.clientX, event.clientY);
    const w0 = zone.w;
    const h0 = zone.h;
    let moved = false;
    drag(
      (e) => {
        const p = viewport.toWorld(e.clientX, e.clientY);
        moved = true;
        zone.w = Math.max(ZONE_MIN.w, snap(w0 + p.x - start.x));
        zone.h = Math.max(ZONE_MIN.h, snap(h0 + p.y - start.y));
        store.emit('zones');
      },
      () => {
        if (moved) store.commit(`zsize${id}`);
      },
    );
  }

  function drag(onMove, onDone) {
    const up = (e) => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', up);
      onDone(e);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', up);
  }

  /** Shift+drag on the background: draw a box and select the nodes it touches. */
  function onBoxSelect(event) {
    event.preventDefault();
    const start = viewport.toWorld(event.clientX, event.clientY);
    const box = sv('rect', { class: 'select-box', x: start.x, y: start.y, width: 0, height: 0 });
    layerOver.append(box);
    const rect = (e) => {
      const p = viewport.toWorld(e.clientX, e.clientY);
      return {
        x: Math.min(start.x, p.x),
        y: Math.min(start.y, p.y),
        w: Math.abs(p.x - start.x),
        h: Math.abs(p.y - start.y),
      };
    };
    const onMove = (e) => {
      const r = rect(e);
      box.setAttribute('x', r.x);
      box.setAttribute('y', r.y);
      box.setAttribute('width', r.w);
      box.setAttribute('height', r.h);
    };
    drag(onMove, (e) => {
      box.remove();
      const r = e && e.clientX !== undefined ? rect(e) : { x: start.x, y: start.y, w: 0, h: 0 };
      if (r.w < 4 && r.h < 4) return;
      const hit = store.nodes
        .filter((n) => {
          const size = nodeSize(n);
          return n.x < r.x + r.w && n.x + size.w > r.x && n.y < r.y + r.h && n.y + size.h > r.y;
        })
        .map((n) => n.id);
      store.selectMany(hit);
    });
  }

  return { onNodeDown, onZoneDown, onZoneResize, onBoxSelect };
}
