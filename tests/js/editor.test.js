import assert from 'node:assert/strict';
import { test } from 'node:test';
import { nodeSize } from '../../web/js/geometry.js';
import { alignPositions, copyNodes, distributePositions, parseClipboard, pasteNodes } from '../../web/js/layout-ops.js';
import { normalize, sample, sampleFor } from '../../web/js/model.js';
import { searchNodes } from '../../web/js/search.js';
import { Store } from '../../web/js/store.js';

const netStore = () => new Store(normalize(sampleFor('network')));

test('align: edges and centres', () => {
  const store = netStore();
  const nodes = ['c1', 'c2', 'c3'].map((id) => store.node(id));
  const left = Math.min(...nodes.map((n) => n.x));
  assert.deepEqual(
    Object.values(alignPositions(nodes, 'left')).map((p) => p.x),
    [left, left, left],
  );
  const right = Math.max(...nodes.map((n) => n.x + nodeSize(n).w));
  for (const n of nodes) assert.equal(alignPositions(nodes, 'right')[n.id].x + nodeSize(n).w, right);
  const top = Math.min(...nodes.map((n) => n.y));
  assert.ok(Object.values(alignPositions(nodes, 'top')).every((p) => p.y === top));
  const centers = Object.entries(alignPositions(nodes, 'vcenter')).map(
    ([id, p]) => p.y + nodeSize(store.node(id)).h / 2,
  );
  assert.ok(Math.max(...centers) - Math.min(...centers) <= 1);
  assert.deepEqual(alignPositions(nodes.slice(0, 1), 'left'), {}); // nothing to align with
});

test('distribute: equal gaps, outer nodes stay', () => {
  const nodes = [0, 100, 700].map((x, i) => ({ id: `n${i}`, type: 'client', x, y: 0 }));
  const out = distributePositions(nodes, 'x');
  const w = nodeSize(nodes[0]).w;
  assert.equal(out.n0.x, 0);
  assert.equal(out.n2.x, 700);
  const gap1 = out.n1.x - (out.n0.x + w);
  const gap2 = out.n2.x - (out.n1.x + w);
  assert.ok(Math.abs(gap1 - gap2) <= 1);
  assert.deepEqual(distributePositions(nodes.slice(0, 2), 'x'), {});
});

test('copy and paste keep inner links only, with new ids and shifted positions', () => {
  const store = netStore();
  store.selectMany(['sw1', 'c1', 'c2']);
  const clip = store.copySelection();
  assert.equal(clip.nodes.length, 3);
  assert.equal(clip.edges.length, 2); // sw1-c1 and sw1-c2; the links to the firewall and the other switch stay out
  const before = store.nodes.length;
  const edgesBefore = store.edges.length;
  assert.equal(store.paste(), true);
  assert.equal(store.nodes.length, before + 3);
  assert.equal(store.edges.length, edgesBefore + 2);
  const pasted = store.selection.ids.map((id) => store.node(id));
  assert.equal(pasted.length, 3);
  assert.ok(pasted.every((n) => !['sw1', 'c1', 'c2'].includes(n.id)));
  assert.equal(pasted.find((n) => n.name === 'Switch core').x, store.node('sw1').x + 48);
  const ids = new Set(pasted.map((n) => n.id));
  const newEdges = store.edges.filter((e) => ids.has(e.from) && ids.has(e.to));
  assert.equal(newEdges.length, 2);
  assert.ok(newEdges.every((e) => e.fp === 4 || e.fp === 5)); // ports kept
  store.paste(); // pasting again moves further, so copies do not stack
  assert.equal(
    store.selection.ids.map((id) => store.node(id)).find((n) => n.name === 'Switch core').x,
    store.node('sw1').x + 96,
  );
  store.undo();
  assert.equal(store.nodes.length, before + 3);
});

test('paste is refused across board kinds and when read-only', () => {
  const net = netStore();
  net.selectMany(['c1', 'c2']);
  const clip = net.copySelection();
  const backup = new Store(normalize(sample()));
  assert.equal(backup.paste(clip), false);
  net.readOnly = true;
  assert.equal(net.paste(clip), false);
});

test('clipboard text from the storage is validated', () => {
  assert.equal(parseClipboard('boh'), null);
  assert.equal(parseClipboard(JSON.stringify({ app: 'altro', nodes: [], edges: [] })), null);
  const clip = copyNodes(normalize(sampleFor('network')), ['c1']);
  const parsed = parseClipboard(JSON.stringify(clip));
  assert.equal(parsed.kind, 'network');
  assert.equal(parsed.nodes.length, 1);
  assert.equal(parseClipboard(JSON.stringify({ ...clip, nodes: [{ type: 'inesistente' }] })).nodes.length, 0);
  const moved = pasteNodes(clip, 10, 20);
  assert.equal(moved.nodes[0].x, clip.nodes[0].x + 10);
});

test('multi selection: toggle, select all, delete with links, undo', () => {
  const store = netStore();
  store.select({ kind: 'node', id: 'c1' });
  store.toggleSelected('c2');
  assert.deepEqual(store.selection, { kind: 'multi', ids: ['c1', 'c2'] });
  store.toggleSelected('c1');
  assert.deepEqual(store.selection, { kind: 'node', id: 'c2' }); // back to a single node
  store.toggleSelected('c2');
  assert.equal(store.selection, null);
  store.selectAll();
  assert.equal(store.selection.ids.length, store.nodes.length);

  store.selectMany(['c1', 'c2']);
  const nodes = store.nodes.length;
  const edges = store.edges.length;
  store.deleteSelection();
  assert.equal(store.nodes.length, nodes - 2);
  assert.ok(store.edges.length < edges && store.edges.every((e) => store.node(e.from) && store.node(e.to)));
  assert.equal(store.selection, null);
  store.undo();
  assert.equal(store.nodes.length, nodes);
  assert.equal(store.edges.length, edges);
});

test('moving and aligning a selection is one undo step each', () => {
  const store = netStore();
  store.selectMany(['c3', 'c4']);
  const y3 = store.node('c3').y;
  store.node('c4').y = y3 + 64;
  store.commit();
  assert.equal(store.alignSelection('top'), true);
  assert.equal(store.node('c4').y, y3);
  store.undo();
  assert.equal(store.node('c4').y, y3 + 64);
  assert.equal(store.alignSelection('top') && store.alignSelection('top'), false); // already aligned: no new step
  store.readOnly = true;
  store.node('c4').y = 0;
  assert.equal(store.alignSelection('bottom'), false);
});

test('a stale multi selection shrinks when nodes disappear (undo/redo)', () => {
  const store = netStore();
  store.selectMany(['c1', 'c2', 'c3']);
  store._clearStaleSelection();
  store.state.nodes = store.state.nodes.filter((n) => n.id !== 'c2');
  store._clearStaleSelection();
  assert.deepEqual(store.selection, { kind: 'multi', ids: ['c1', 'c3'] });
  store.state.nodes = store.state.nodes.filter((n) => n.id !== 'c3');
  store._clearStaleSelection();
  assert.deepEqual(store.selection, { kind: 'node', id: 'c1' });
});

test('search by name, address, place, type; accents ignored; every word must match', () => {
  const board = normalize(sampleFor('network'));
  const hits = searchNodes(board, 'anagrafe').map((n) => n.name);
  assert.deepEqual(hits.slice(0, 2), ['PC anagrafe 1', 'Stampante anagrafe']); // name matches first
  assert.ok(hits.includes('Switch ufficio')); // found through its location/notes
  assert.deepEqual(
    searchNodes(board, '192.168.20.31').map((n) => n.name),
    ['PC anagrafe 1'],
  );
  assert.deepEqual(
    searchNodes(board, 'stampante anagrafe').map((n) => n.name),
    ['Stampante anagrafe'],
  );
  assert.equal(searchNodes(board, 'CED').length >= 2, true); // location field
  assert.equal(searchNodes(board, 'firewall')[0].name, 'Firewall di sede');
  assert.equal(searchNodes(board, 'àccénti zzz').length, 0);
  assert.deepEqual(searchNodes(board, '   '), []);
  assert.ok(searchNodes(board, 'switch', 1).length === 1);
});

test('the clipboard of the versions called "Lavagna" is still pasted', () => {
  const old = { app: 'lavagna-backup', kind: 'backup', nodes: [{ id: 'a', type: 'source', x: 0, y: 0 }], edges: [] };
  assert.equal(parseClipboard(JSON.stringify(old)).nodes.length, 1);
  assert.equal(parseClipboard(JSON.stringify({ ...old, app: 'something-else' })), null);
  const board = { kind: 'backup', nodes: [{ id: 'a', type: 'source', x: 0, y: 0 }], edges: [] };
  assert.equal(copyNodes(board, ['a']).app, 'nodeatlas');
});
