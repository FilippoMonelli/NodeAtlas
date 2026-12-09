// Alignment and distribution of several nodes, copy and paste: pure functions on plain data.

import { nodeSize } from './geometry.js';
import { normalize } from './model.js';
import { uid } from './util.js';

/** @typedef {import('./types.js').BoardNode} BoardNode */
/** @typedef {import('./types.js').Edge} Edge */
/** @typedef {import('./types.js').Clip} Clip */
/** @typedef {Record<string, { x: number, y: number }>} Positions node id -> new position */

const round = Math.round;
// What the clipboard of copied nodes says it is (the first name of the application is still accepted).
const CLIP_APP = 'nodeatlas';
const CLIP_APPS = [CLIP_APP, 'lavagna-backup'];

/**
 * New positions { id: {x, y} } after aligning `nodes`.
 * @param {BoardNode[]} nodes
 * @param {'left' | 'hcenter' | 'right' | 'top' | 'vcenter' | 'bottom'} mode
 * @returns {Positions}
 */
export function alignPositions(nodes, mode) {
  if (nodes.length < 2) return {};
  const boxes = nodes.map((n) => ({ n, ...nodeSize(n) }));
  const left = Math.min(...boxes.map((b) => b.n.x));
  const right = Math.max(...boxes.map((b) => b.n.x + b.w));
  const top = Math.min(...boxes.map((b) => b.n.y));
  const bottom = Math.max(...boxes.map((b) => b.n.y + b.h));
  /** @type {Positions} */
  const out = {};
  for (const { n, w, h } of boxes) {
    const p = { x: n.x, y: n.y };
    if (mode === 'left') p.x = left;
    else if (mode === 'right') p.x = right - w;
    else if (mode === 'hcenter') p.x = round((left + right) / 2 - w / 2);
    else if (mode === 'top') p.y = top;
    else if (mode === 'bottom') p.y = bottom - h;
    else if (mode === 'vcenter') p.y = round((top + bottom) / 2 - h / 2);
    out[n.id] = p;
  }
  return out;
}

/**
 * Equal gaps between nodes along an axis; the outer two stay where they are. Needs 3 or more.
 * @param {BoardNode[]} nodes
 * @param {'x' | 'y'} axis
 * @returns {Positions}
 */
export function distributePositions(nodes, axis) {
  if (nodes.length < 3) return {};
  const horizontal = axis === 'x';
  const items = nodes
    .map((n) => ({ n, size: horizontal ? nodeSize(n).w : nodeSize(n).h, at: horizontal ? n.x : n.y }))
    .sort((a, b) => a.at - b.at);
  const first = items[0].at;
  const last = items[items.length - 1];
  const span = last.at + last.size - first;
  const gap = (span - items.reduce((sum, i) => sum + i.size, 0)) / (items.length - 1);
  /** @type {Positions} */
  const out = {};
  let cursor = first;
  for (const item of items) {
    out[item.n.id] = horizontal ? { x: round(cursor), y: item.n.y } : { x: item.n.x, y: round(cursor) };
    cursor += item.size + gap;
  }
  return out;
}

/**
 * What goes to the clipboard: the nodes and the links between them.
 * @param {import('./types.js').Board} board
 * @param {string[]} ids
 * @returns {Clip | null} null when none of the ids is on the board
 */
export function copyNodes(board, ids) {
  const wanted = new Set(ids);
  const nodes = board.nodes.filter((n) => wanted.has(n.id));
  if (!nodes.length) return null;
  const edges = board.edges.filter((e) => wanted.has(e.from) && wanted.has(e.to));
  return {
    app: CLIP_APP,
    kind: board.kind,
    nodes: JSON.parse(JSON.stringify(nodes)),
    edges: JSON.parse(JSON.stringify(edges)),
  };
}

/**
 * Fresh copies of clipboard content, moved by (dx, dy). Ids are new; links are remapped.
 * @param {Clip} clip
 * @param {number} dx
 * @param {number} dy
 * @returns {{ nodes: BoardNode[], edges: Edge[] }}
 */
export function pasteNodes(clip, dx, dy) {
  /** @type {Map<string, string>} old id -> id of the copy */
  const ids = new Map();
  // the ports of the level above belong to the parent board: they are not pasted
  const nodes = clip.nodes
    .filter((n) => n.type !== 'uplink')
    .map((n) => {
      /** @type {BoardNode} */
      const copy = JSON.parse(JSON.stringify(n));
      copy.id = uid('n');
      ids.set(n.id, copy.id);
      delete copy.sub; // a copy never points to the same sub-project board (each board has one parent)
      delete copy.mirror; // nor is it kept equal to a node of the parent board: it is a node of its own
      copy.x = n.x + dx;
      copy.y = n.y + dy;
      for (const s of copy.schedules || []) s.id = uid('s');
      return copy;
    });
  // a pasted guest stays in its pasted host; without its host in the clip it becomes a free node
  for (const copy of nodes) {
    if (copy.host && ids.has(copy.host)) copy.host = ids.get(copy.host);
    else delete copy.host;
  }
  const edges = clip.edges
    .filter((e) => ids.has(e.from) && ids.has(e.to))
    .map((e) => {
      /** @type {Edge} */
      const edge = { ...JSON.parse(JSON.stringify(e)), id: uid('e'), from: ids.get(e.from), to: ids.get(e.to) };
      delete edge.auto;
      return edge;
    });
  return { nodes, edges };
}

/**
 * Clipboard text from the browser storage, checked: null when it is not ours or is malformed.
 * @param {string} text
 * @returns {Clip | null}
 */
export function parseClipboard(text) {
  try {
    const clip = JSON.parse(text);
    if (!clip || !CLIP_APPS.includes(clip.app) || !Array.isArray(clip.nodes) || !Array.isArray(clip.edges)) return null;
    const clean = normalize({ kind: clip.kind, nodes: clip.nodes, edges: clip.edges });
    return { app: clip.app, kind: clean.kind, nodes: clean.nodes, edges: clean.edges };
  } catch {
    return null;
  }
}
