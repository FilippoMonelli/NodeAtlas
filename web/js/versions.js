// What differs between two versions of a board (names are what people recognise).

import { t, tn } from './i18n.js';

const label = (node) => node.name || node.type;
const key = (value) => JSON.stringify(value);

/** Node without its position, to tell "edited" from "only moved". */
function content(node) {
  const { x, y, ...rest } = node;
  return key(rest);
}

/**
 * Compare two boards (plain data). `from` is the board as it is now, `to` the one that
 * would replace it: `added` exists only in `to`, `removed` only in `from`.
 */
export function diffBoards(from, to) {
  const a = new Map((from.nodes || []).map((n) => [n.id, n]));
  const b = new Map((to.nodes || []).map((n) => [n.id, n]));
  const added = [...b.values()].filter((n) => !a.has(n.id)).map(label);
  const removed = [...a.values()].filter((n) => !b.has(n.id)).map(label);
  const changed = [];
  const moved = [];
  for (const [id, now] of a) {
    const then = b.get(id);
    if (!then) continue;
    if (content(now) !== content(then)) changed.push(label(then));
    else if (now.x !== then.x || now.y !== then.y) moved.push(label(then));
  }
  const ea = new Map((from.edges || []).map((e) => [e.id, e]));
  const eb = new Map((to.edges || []).map((e) => [e.id, e]));
  const edgesAdded = [...eb.keys()].filter((id) => !ea.has(id)).length;
  const edgesRemoved = [...ea.keys()].filter((id) => !eb.has(id)).length;
  const edgesChanged = [...ea].filter(([id, e]) => eb.has(id) && key(e) !== key(eb.get(id))).length;
  const sameName = (from.name || '') === (to.name || '');
  const zones = key(from.zones || []) !== key(to.zones || []);
  const vlans = key(from.vlans || []) !== key(to.vlans || []);
  const none =
    !added.length &&
    !removed.length &&
    !changed.length &&
    !moved.length &&
    !edgesAdded &&
    !edgesRemoved &&
    !edgesChanged &&
    sameName &&
    !zones &&
    !vlans;
  return {
    added,
    removed,
    changed,
    moved,
    edgesAdded,
    edgesRemoved,
    edgesChanged,
    renamed: !sameName,
    zones,
    vlans,
    none,
  };
}

const list = (names) => {
  const shown = names.slice(0, 4).join(', ');
  return names.length > 4 ? t('{shown} e altri {n}', { shown, n: names.length - 4 }) : shown;
};

/** Sentences describing the diff, for the history dialog. */
export function describeDiff(diff) {
  if (diff.none) return [t('Identica alla lavagna attuale.')];
  const lines = [];
  if (diff.added.length)
    lines.push(
      tn('Ricompare {n} nodo: {names}.', 'Ricompaiono {n} nodi: {names}.', diff.added.length, {
        names: list(diff.added),
      }),
    );
  if (diff.removed.length)
    lines.push(
      tn('Scompare {n} nodo: {names}.', 'Scompaiono {n} nodi: {names}.', diff.removed.length, {
        names: list(diff.removed),
      }),
    );
  if (diff.changed.length)
    lines.push(
      tn('{n} nodo torna come era: {names}.', '{n} nodi tornano come erano: {names}.', diff.changed.length, {
        names: list(diff.changed),
      }),
    );
  if (diff.moved.length)
    lines.push(
      tn('{n} nodo torna nella posizione di allora.', '{n} nodi tornano nella posizione di allora.', diff.moved.length),
    );
  const links = [];
  if (diff.edgesAdded) links.push(t('{n} ricompaiono', { n: diff.edgesAdded }));
  if (diff.edgesRemoved) links.push(t('{n} scompaiono', { n: diff.edgesRemoved }));
  if (diff.edgesChanged) links.push(t('{n} cambiano', { n: diff.edgesChanged }));
  if (links.length) lines.push(t('Collegamenti: {list}.', { list: links.join(', ') }));
  if (diff.renamed) lines.push(t('Cambia il nome della lavagna.'));
  if (diff.zones) lines.push(t('Cambiano le zone.'));
  if (diff.vlans) lines.push(t('Cambiano le VLAN.'));
  return lines;
}
