// Draws nodes and links as SVG. Reads the store, never changes it.
// The elements themselves are built in node-svg.js, edge-svg.js and zone-svg.js; this keeps them in step with the store.

import { portUsage } from '../graph.js';
import { t } from '../i18n.js';
import { buildEdge } from './edge-svg.js';
import { buildNode } from './node-svg.js';
import { buildZone } from './zone-svg.js';

// ---- renderer -----------------------------------------------------------

export class BoardRenderer {
  constructor({ store, layerZones, layerEdges, layerNodes, onNodeDown, onEdgeDown, onZoneDown, onZoneResize }) {
    this.store = store;
    this.layerZones = layerZones;
    this.onZoneDown = onZoneDown;
    this.onZoneResize = onZoneResize;
    this.zoneEls = new Map();
    this.layerEdges = layerEdges;
    this.layerNodes = layerNodes;
    this.onNodeDown = onNodeDown;
    this.onNodeOpen = (id) => this.store.openSub && this.store.openSub(id);
    this.onEdgeDown = onEdgeDown;
    this.nodeEls = new Map();
    this.edgeEls = new Map();
    this.dropTarget = null; // node highlighted while a link is being drawn
    this.dragging = new Set(); // nodes being dragged onto a host: the pointer must see through them
  }

  /**
   * Server-side status of the board a sub-project node points to (null while unknown); for a port of the level
   * above, the name of the parent board.
   */
  infoOf(node) {
    if (node.type === 'uplink') return { parentName: this.store.parent ? this.store.parent.name : null };
    return node.type === 'subproject' && node.sub ? this.store.subInfo.get(node.sub.board) || null : null;
  }

  renderZones() {
    this.layerZones.replaceChildren();
    this.zoneEls.clear();
    for (const zone of this.store.state.zones || []) {
      const g = buildZone(zone, this.onZoneDown, this.onZoneResize);
      this.layerZones.append(g);
      this.zoneEls.set(zone.id, g);
    }
    this.applySelection();
  }

  /**
   * Move node elements to their current positions (after a group, a zone or an alignment moved them) and
   * redraw the links that follow them. `ids`: the nodes that moved (all of them when not given).
   */
  refreshPositions(ids = null) {
    const moved = ids ? new Set(ids) : null;
    for (const [id, el] of this.nodeEls) {
      if (moved && !moved.has(id)) continue;
      const node = this.store.node(id);
      if (node) el.setAttribute('transform', `translate(${node.x} ${node.y})`);
    }
    if (moved) this.redrawEdgesOf(moved);
    else this.renderEdges();
  }

  renderAll() {
    this.renderZones();
    this.layerNodes.replaceChildren();
    this.nodeEls.clear();
    const usage = portUsage(this.store.edges);
    // guests are drawn after (on top of) their host
    const depth = (node) => {
      let d = 0;
      for (let cur = node; cur.host && d < 32; d += 1) cur = this.store.node(cur.host) || {};
      return d;
    };
    const ordered = this.store.nodes
      .map((node) => [depth(node), node])
      .sort((a, b) => a[0] - b[0])
      .map(([, node]) => node);
    for (const node of ordered) {
      const el = buildNode(
        node,
        this.onNodeDown,
        usage.get(node.id) || new Map(),
        this.infoOf(node),
        this.onNodeOpen,
        this.store.monitoring,
      );
      this.layerNodes.append(el);
      this.nodeEls.set(node.id, el);
    }
    this.renderEdges();
    this.updateStatus();
  }

  /** Colour the status dots from store.liveStatus, without redrawing the nodes. */
  updateStatus() {
    for (const [id, el] of this.nodeEls) {
      const dot = el.querySelector('.live-dot');
      if (!dot) continue;
      const status = this.store.liveStatus.get(id);
      const state = status && ['up', 'down', 'degraded'].includes(status.state) ? status.state : 'unknown';
      dot.setAttribute('class', `live-dot ${state}`);
      const title = dot.querySelector('title');
      if (title) {
        const text =
          state === 'up'
            ? t('Raggiungibile')
            : state === 'down'
              ? t('Non raggiungibile')
              : state === 'degraded'
                ? t('Raggiungibile ma lento')
                : t('In attesa del primo controllo');
        title.textContent =
          status && status.latency_ms != null && (state === 'up' || state === 'degraded')
            ? `${text} · ${Math.round(status.latency_ms)} ms`
            : text;
      }
    }
  }

  /** The element of one link (null when one of its nodes is missing). `vlans`: Map id -> VLAN. */
  edgeElement(edge, vlans) {
    const from = this.store.node(edge.from);
    const to = this.store.node(edge.to);
    if (!from || !to) return null;
    const carried = (edge.vlans || []).map((id) => vlans.get(id)).filter(Boolean);
    return buildEdge(edge, from, to, this.onEdgeDown, carried, this.store.state.kind !== 'network');
  }

  vlanMap() {
    return new Map((this.store.state.vlans || []).map((v) => [v.id, v]));
  }

  renderEdges() {
    this.layerEdges.replaceChildren();
    this.edgeEls.clear();
    const vlans = this.vlanMap();
    for (const edge of this.store.edges) {
      const el = this.edgeElement(edge, vlans);
      if (!el) continue;
      this.layerEdges.append(el);
      this.edgeEls.set(edge.id, el);
    }
    this.updatePortUsage();
    this.applySelection();
  }

  /**
   * Redraw only the links that touch the given nodes (moved, or changed size). The others, and the port
   * usage, stay as they are: dragging a node on a large board must not rebuild every link at each step.
   */
  redrawEdgesOf(ids) {
    const vlans = this.vlanMap();
    const sel = this.store.selection;
    for (const edge of this.store.edges) {
      if (!ids.has(edge.from) && !ids.has(edge.to)) continue;
      const old = this.edgeEls.get(edge.id);
      const el = this.edgeElement(edge, vlans);
      if (!old || !el) continue;
      old.replaceWith(el);
      this.edgeEls.set(edge.id, el);
      this.markEdge(edge.id, el, sel);
    }
  }

  /** Mark ports that have links (links change without the nodes being redrawn). */
  updatePortUsage() {
    const usage = portUsage(this.store.edges);
    for (const [id, el] of this.nodeEls) {
      const ports = el.querySelectorAll('.port');
      if (!ports.length) continue;
      const used = usage.get(id) || new Map();
      ports.forEach((p) => p.classList.toggle('used', used.has(Number(p.getAttribute('data-port')))));
    }
  }

  /** Redraw one node after its content changed. */
  refreshNode(id) {
    const node = this.store.node(id);
    const old = this.nodeEls.get(id);
    if (!node || !old) return;
    const el = buildNode(
      node,
      this.onNodeDown,
      portUsage(this.store.edges).get(id) || new Map(),
      this.infoOf(node),
      this.onNodeOpen,
      this.store.monitoring,
    );
    old.replaceWith(el);
    this.nodeEls.set(id, el);
    this.updateStatus();
    this.applySelection();
    this.redrawEdgesOf(new Set([id])); // its size may have changed: only its own links move
  }

  /** Move one node's element and redraw the links that follow it. */
  setPosition(id) {
    const node = this.store.node(id);
    const el = this.nodeEls.get(id);
    if (node && el) el.setAttribute('transform', `translate(${node.x} ${node.y})`);
    this.redrawEdgesOf(new Set([id]));
  }

  markEdge(id, el, sel = this.store.selection) {
    const selected = !!sel && sel.kind === 'edge' && sel.id === id;
    el.classList.toggle('sel', selected);
    const line = el.querySelector('.edge');
    if (line && line.hasAttribute('marker-end'))
      line.setAttribute('marker-end', selected ? 'url(#arrSel)' : 'url(#arr)');
  }

  applySelection() {
    const sel = this.store.selection;
    for (const [id, el] of this.nodeEls) {
      el.classList.toggle('dragging', this.dragging.has(id));
      el.classList.toggle('drop', id === this.dropTarget);
      el.classList.toggle(
        'sel',
        !!sel && ((sel.kind === 'node' && sel.id === id) || (sel.kind === 'multi' && sel.ids.includes(id))),
      );
    }
    for (const [id, el] of this.zoneEls) {
      el.classList.toggle('sel', !!sel && sel.kind === 'zone' && sel.id === id);
    }
    for (const [id, el] of this.edgeEls) this.markEdge(id, el, sel);
  }

  /** Mark the nodes being dragged (also on the elements a redraw creates meanwhile, e.g. after an autosave). */
  setDragging(ids) {
    this.dragging = new Set(ids);
    for (const [id, el] of this.nodeEls) el.classList.toggle('dragging', this.dragging.has(id));
  }

  /** Highlight the node (and port) a link is about to be dropped on. */
  setDropTarget(id, port = null) {
    // only the previous target and the new one change: no need to visit every node and port
    for (const nodeId of new Set([this.dropTarget, id])) {
      const el = nodeId != null ? this.nodeEls.get(nodeId) : null;
      if (!el) continue;
      el.classList.toggle('drop', nodeId === id);
      el.querySelectorAll('.port').forEach((p) => {
        p.classList.toggle('drop', nodeId === id && port != null && Number(p.getAttribute('data-port')) === port);
      });
    }
    this.dropTarget = id;
  }
}
