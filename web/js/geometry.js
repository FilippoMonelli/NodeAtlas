// Size of nodes and position of their ports. Pure functions, shared by drawing, links and export.
//
// A node without ports is W x H. A node with ports (switch, firewall, access point) gets a
// strip of numbered port cells under its header; more ports mean more rows.

import { H, TYPES, W } from './config.js';

/** @typedef {import('./types.js').BoardNode} BoardNode */
/** @typedef {import('./types.js').Edge} Edge */
/** @typedef {{ x: number, y: number }} Point */

export const PORT_CELL = 20; // width of one port cell, in board units
export const PORT_SIZE = 15; // drawn size of the square inside the cell
export const PORT_STRIP_TOP = 94; // y of the first port row (below the summary line of the node)
const WIDE_W = 316;
const WIDE_FROM = 25; // from this many ports on, the node is drawn wider

/**
 * An embedded node (see "Hosting" below) is drawn as a row inside its host: it shows no port strip.
 * @type {(node: BoardNode | null | undefined) => boolean}
 */
export const hasPorts = (node) => !!(node && !EMBEDDED.has(node) && TYPES[node.type] && TYPES[node.type].ports);

/**
 * A patch panel can link one of its ports to another of its own ports (a patch cord on the same panel).
 * @type {(node: BoardNode | null | undefined) => boolean}
 */
export const canLinkToItself = (node) => !!node && node.type === 'patchpanel';

/**
 * Is a link from `node` port `fp` to the same node, port `tp`, allowed? Two different, existing ports.
 * @param {BoardNode} node
 * @param {number | null} fp
 * @param {number | null} tp
 */
export function validSelfLink(node, fp, tp) {
  const count = portCount(node);
  return (
    canLinkToItself(node) &&
    typeof fp === 'number' &&
    typeof tp === 'number' &&
    Number.isInteger(fp) &&
    Number.isInteger(tp) &&
    fp !== tp &&
    fp >= 1 &&
    tp >= 1 &&
    fp <= count &&
    tp <= count
  );
}

/**
 * Ports of a node, within the limits of its type; 0 for types without ports.
 * @param {Partial<BoardNode>} node also a raw node, before normalize()
 * @returns {number}
 */
export function portCount(node) {
  const spec = node && node.type && TYPES[node.type] && TYPES[node.type].ports;
  if (!spec) return 0;
  const n = Math.round(Number(node.ports));
  return Math.min(spec.max, Math.max(spec.min, Number.isFinite(n) ? n : spec.default));
}

/** @param {BoardNode} node @returns {number} */
export function portsPerRow(node) {
  return Math.max(1, Math.floor((nodeWidth(node) - 28) / PORT_CELL));
}

/** @param {BoardNode} node @returns {number} */
export function nodeWidth(node) {
  const embedded = EMBEDDED.get(node);
  if (embedded) return embedded.w;
  return hasPorts(node) && portCount(node) >= WIDE_FROM ? WIDE_W : W;
}

/**
 * Height of the node itself, without what it hosts.
 * @param {BoardNode} node
 * @returns {number}
 */
export function baseHeight(node) {
  if (EMBEDDED.has(node)) return ROW_H;
  if (!hasPorts(node)) return H;
  const rows = Math.ceil(portCount(node) / portsPerRow(node));
  return PORT_STRIP_TOP + rows * PORT_CELL + 8;
}

/** @param {BoardNode} node @returns {number} */
export function nodeHeight(node) {
  return baseHeight(node) + hostedHeight(node);
}

/** @param {BoardNode} node @returns {{ w: number, h: number }} */
export function nodeSize(node) {
  return { w: nodeWidth(node), h: nodeHeight(node) };
}

/**
 * Port numbers are 1-based. Returns the cell's top-left corner relative to the node.
 * @param {BoardNode} node
 * @param {number} port
 * @returns {Point}
 */
export function portCell(node, port) {
  const index = port - 1;
  const perRow = portsPerRow(node);
  const row = Math.floor(index / perRow);
  const col = index % perRow;
  return {
    x: 14 + col * PORT_CELL + (PORT_CELL - PORT_SIZE) / 2,
    y: PORT_STRIP_TOP + row * PORT_CELL + (PORT_CELL - PORT_SIZE) / 2,
  };
}

/**
 * Centre of a port in board coordinates, or null when the node has no such port.
 * @param {BoardNode} node
 * @param {number | null} port
 * @returns {Point | null}
 */
export function portAnchor(node, port) {
  if (!hasPorts(node) || typeof port !== 'number' || !Number.isInteger(port) || port < 1 || port > portCount(node))
    return null;
  const cell = portCell(node, port);
  return { x: node.x + cell.x + PORT_SIZE / 2, y: node.y + cell.y + PORT_SIZE / 2 };
}

/**
 * Lowest port with no link yet (links to `ignoreEdgeId` do not count), or the first port if all are used.
 * @param {BoardNode} node
 * @param {Edge[]} edges
 * @param {string | null} [ignoreEdgeId]
 * @returns {number | null} null for a node without ports
 */
export function firstFreePort(node, edges, ignoreEdgeId = null) {
  const count = portCount(node);
  if (!count) return null;
  const used = new Set();
  for (const e of edges) {
    if (e.id === ignoreEdgeId) continue;
    if (e.from === node.id && e.fp) used.add(e.fp);
    if (e.to === node.id && e.tp) used.add(e.tp);
  }
  for (let p = 1; p <= count; p += 1) if (!used.has(p)) return p;
  return 1;
}

// ---- hosting: virtual machines, containers and services inside a server ----------------------------
//
// A node can be *embedded* in another one: `node.host` is the id of its host. A VM, a container or a service
// running on a physical server is drawn as a compact row inside the server, which grows to make room; a VM
// can host containers and services, a container can host services. The embedded node keeps everything a node
// has (fields, monitoring, links, its own inspector). Its position is not chosen by the user: layoutHosting()
// stacks the rows inside the host (in the order of their current y) and resizes the hosts. Sizes are kept in
// WeakMaps, not in the nodes, so they never end up in the saved board.

export const ROW_H = 44; // height of an embedded row (without what it hosts in turn)
export const HOSTED_TOP = 26; // the "Hosted" caption above the rows
export const HOSTED_PAD = 8;
export const HOSTED_GAP = 6;

/** What each type can host. A `server` that is itself embedded is a virtual server: it hosts like a VM. */
/** @type {Record<string, string[]>} */
const HOSTS = {
  server: ['vm', 'container', 'service', 'server'],
  vm: ['container', 'service'],
  container: ['service'],
};
export const EMBEDDABLE = new Set(['vm', 'container', 'service', 'server']);

/** @type {WeakMap<BoardNode, { w: number, depth: number }>} embedded node -> its row */
const EMBEDDED = new WeakMap();
/** @type {WeakMap<BoardNode, number>} host node -> height of its hosted block */
const HOSTED = new WeakMap();

/** @type {(node: BoardNode) => boolean} */
export const isEmbedded = (node) => EMBEDDED.has(node);
/** @type {(node: BoardNode) => number} */
export const hostedHeight = (node) => HOSTED.get(node) || 0;

/**
 * Whether a node of type `childType` can be embedded in `host`.
 * @param {BoardNode | null | undefined} host
 * @param {string} childType
 */
export function canHostType(host, childType) {
  if (!host || !EMBEDDABLE.has(childType)) return false;
  const type = host.type === 'server' && host.host ? 'vm' : host.type;
  return (HOSTS[type] || []).includes(childType);
}

/**
 * Ids of the nodes embedded in `id`, at any depth.
 * @param {BoardNode[]} nodes
 * @param {string} id
 * @returns {Set<string>}
 */
export function descendantsOf(nodes, id) {
  const children = new Map();
  for (const n of nodes) if (n.host) (children.get(n.host) || children.set(n.host, []).get(n.host)).push(n.id);
  const out = new Set();
  const stack = [...(children.get(id) || [])];
  while (stack.length) {
    const next = stack.pop();
    if (out.has(next)) continue;
    out.add(next);
    stack.push(...(children.get(next) || []));
  }
  return out;
}

/**
 * Whether `node` may be moved into `host`: an allowed type, not itself, not one of its own guests.
 * @param {BoardNode[]} nodes
 * @param {BoardNode | null | undefined} node
 * @param {BoardNode | null | undefined} host
 */
export function canEmbed(nodes, node, host) {
  return (
    !!node &&
    !!host &&
    node.id !== host.id &&
    canHostType(host, node.type) &&
    !descendantsOf(nodes, node.id).has(host.id)
  );
}

/**
 * Valid host of each node (id -> host node), ignoring hosts that do not exist, do not accept that type or
 * would make a loop. A node with an invalid `host` is simply drawn as a free node.
 * @param {BoardNode[]} nodes
 * @returns {Map<string, BoardNode>}
 */
export function validHosts(nodes) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const out = new Map();
  for (const node of nodes) {
    const host = node.host ? byId.get(node.host) : null;
    if (host && host.id !== node.id && canHostType(host, node.type)) out.set(node.id, host);
  }
  for (const id of [...out.keys()]) {
    // cut loops
    const seen = new Set([id]);
    let cur = out.get(id);
    while (cur && out.has(cur.id)) {
      if (seen.has(cur.id)) {
        out.delete(id);
        break;
      }
      seen.add(cur.id);
      cur = out.get(cur.id);
    }
  }
  return out;
}

/**
 * Place every embedded node inside its host and compute the hosts' sizes. Returns the ids of the nodes whose
 * position or size changed (to redraw them).
 * @param {BoardNode[]} nodes
 * @returns {Set<string>}
 */
export function layoutHosting(nodes) {
  const hosts = validHosts(nodes);
  /** @type {Map<string, BoardNode[]>} host id -> its guests */
  const children = new Map();
  for (const node of nodes) {
    const host = hosts.get(node.id);
    if (!host) continue;
    const guests = children.get(host.id);
    if (guests) guests.push(node);
    else children.set(host.id, [node]);
  }
  /** @type {Set<string>} */
  const changed = new Set();
  const before = new Map(nodes.map((n) => [n.id, `${n.x},${n.y},${nodeWidth(n)},${nodeHeight(n)}`]));
  for (const node of nodes) {
    EMBEDDED.delete(node);
    HOSTED.delete(node);
  }

  /** @param {BoardNode} host @param {number} depth */
  function place(host, depth) {
    const list = (children.get(host.id) || []).sort(
      (a, b) => a.y - b.y || String(a.name).localeCompare(String(b.name)),
    );
    if (!list.length) return;
    const width = nodeWidth(host) - 2 * HOSTED_PAD;
    let y = host.y + baseHeight(host) + HOSTED_TOP;
    for (const child of list) {
      EMBEDDED.set(child, { w: width, depth });
      child.x = host.x + HOSTED_PAD;
      child.y = y;
      place(child, depth + 1);
      y += nodeHeight(child) + HOSTED_GAP;
    }
    HOSTED.set(host, y - HOSTED_GAP + HOSTED_PAD - (host.y + baseHeight(host)));
  }
  for (const node of nodes) if (!hosts.has(node.id)) place(node, 0);
  for (const node of nodes) {
    if (before.get(node.id) !== `${node.x},${node.y},${nodeWidth(node)},${nodeHeight(node)}`) changed.add(node.id);
  }
  return changed;
}
