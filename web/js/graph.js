// The board as a graph, built once and then queried many times (checks, analysis, drawing). Pure functions, no DOM.

/** Ids reached from `starts` following `adjacency` (a Map id -> [ids]), the starts included. */
export function spread(adjacency, starts) {
  const seen = new Set(starts);
  const queue = [...seen];
  for (let i = 0; i < queue.length; i += 1) {
    for (const to of adjacency.get(queue[i]) || []) {
      if (!seen.has(to)) {
        seen.add(to);
        queue.push(to);
      }
    }
  }
  return seen;
}

/**
 * { byId, next, incoming, neighbours, reach(id) } for a board. `next` follows the arrows, `incoming` goes back
 * along them, `neighbours` ignores the direction. Links to a node that does not exist are left out.
 * reach(id) is the set of ids reachable from `id` following the arrows (without `id`), computed once per node.
 */
export function buildGraph(board) {
  const byId = new Map();
  for (const n of board.nodes) if (!byId.has(n.id)) byId.set(n.id, n);
  const next = new Map();
  const incoming = new Map();
  const neighbours = new Map();
  for (const id of byId.keys()) {
    next.set(id, []);
    incoming.set(id, []);
    neighbours.set(id, []);
  }
  for (const e of board.edges) {
    if (!byId.has(e.from) || !byId.has(e.to)) continue;
    next.get(e.from).push(e.to);
    incoming.get(e.to).push(e.from);
    neighbours.get(e.from).push(e.to);
    neighbours.get(e.to).push(e.from);
  }
  const reached = new Map();
  const reach = (id) => {
    if (!reached.has(id)) {
      const seen = spread(next, [id]);
      seen.delete(id);
      reached.set(id, seen);
    }
    return reached.get(id);
  };
  return { byId, next, incoming, neighbours, reach };
}

/** Map node id -> Map port -> number of links plugged into it, for every node at once. */
export function portUsage(edges) {
  const used = new Map();
  const count = (id, port) => {
    if (!port) return;
    if (!used.has(id)) used.set(id, new Map());
    const ports = used.get(id);
    ports.set(port, (ports.get(port) || 0) + 1);
  };
  for (const e of edges) {
    count(e.from, e.fp);
    count(e.to, e.tp);
  }
  return used;
}
