// Prints the node types of web/js/config.js for one language (argv[2]: it|en) and a few node sizes, as JSON.
// tests/test_bulk_import.py compares it with the table in boards/bulk_import.py, which mirrors it.
globalThis.NODEATLAS_LANG = process.argv[2] === 'en' ? 'en' : 'it';
const { TYPES } = await import('../web/js/config.js');
const { nodeSize } = await import('../web/js/geometry.js');
const out = { types: {}, sizes: {} };
for (const [id, t] of Object.entries(TYPES)) {
  out.types[id] = {
    group: t.group,
    label: t.label,
    ports: t.ports ? [t.ports.min, t.ports.max, t.ports.default] : null,
  };
  if (!t.ports) {
    out.sizes[id] = { 0: Object.values(nodeSize({ type: id })) };
    continue;
  }
  out.sizes[id] = {};
  for (const n of new Set([t.ports.min, t.ports.default, 8, 24, 25, 48, t.ports.max])) {
    if (n >= t.ports.min && n <= t.ports.max) out.sizes[id][n] = Object.values(nodeSize({ type: id, ports: n }));
  }
}
console.log(JSON.stringify(out));
