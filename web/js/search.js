// Finding nodes by what people remember: name, address, location, type, notes.

import { TYPES } from './config.js';
import { locale } from './i18n.js';

const fold = (text) =>
  String(text || '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase();

/** Text a node can be found by. */
function haystack(node) {
  const spec = TYPES[node.type];
  return fold(
    [
      node.name,
      spec.label,
      node.notes,
      ...Object.values(node.fields || {}),
      ...(node.portLabels || []),
      ...(node.custom || []).flatMap((c) => [c.k, c.v]),
    ].join(' \n '),
  );
}

/** Nodes matching every word of `query`, best first (name hits before the rest). Max `limit`. */
export function searchNodes(board, query, limit = 12) {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const scored = [];
  for (const node of board.nodes) {
    const text = haystack(node);
    if (!words.every((w) => text.includes(w))) continue;
    const name = fold(node.name);
    const score = words.every((w) => name.startsWith(w)) ? 0 : words.every((w) => name.includes(w)) ? 1 : 2;
    scored.push({ node, score });
  }
  scored.sort((a, b) => a.score - b.score || fold(a.node.name).localeCompare(fold(b.node.name), locale()));
  return scored.slice(0, limit).map((s) => s.node);
}
