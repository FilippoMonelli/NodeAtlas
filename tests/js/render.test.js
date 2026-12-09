import assert from 'node:assert/strict';
import { test } from 'node:test';
import { JSDOM } from 'jsdom';

const dom = new JSDOM(
  '<!doctype html><html lang="it"><body><svg><g id="z"></g><g id="e"></g><g id="n"></g></svg></body></html>',
  { url: 'http://localhost/', pretendToBeVisual: true },
);
Object.assign(globalThis, { window: dom.window, document: dom.window.document, HTMLElement: dom.window.HTMLElement });

const { BoardRenderer } = await import('../../web/js/board/render.js');
const { normalize, sampleFor } = await import('../../web/js/model.js');
const { Store } = await import('../../web/js/store.js');

function setup(board = normalize(sampleFor('network'))) {
  const store = new Store(board);
  const $ = (id) => document.getElementById(id);
  const renderer = new BoardRenderer({
    store,
    layerZones: $('z'),
    layerEdges: $('e'),
    layerNodes: $('n'),
    onNodeDown() {},
    onEdgeDown() {},
    onZoneDown() {},
    onZoneResize() {},
  });
  store.on('move', ({ id }) => renderer.setPosition(id));
  store.on('nodes-moved', (moved) => renderer.refreshPositions(moved && moved.ids));
  store.on('node', ({ id }) => renderer.refreshNode(id));
  renderer.renderAll();
  return { store, renderer };
}

const pathOf = (renderer, id) => renderer.edgeEls.get(id).querySelector('.edge').getAttribute('d');

test('store index: node() and edge() follow pushes, filters and replaced lists', () => {
  const store = new Store(normalize(sampleFor('network')));
  assert.equal(store.node('sw1').id, 'sw1');
  const added = store.addNode('client', 0, 0);
  assert.equal(store.node(added.id), added);
  store.select({ kind: 'node', id: added.id });
  store.deleteSelection();
  assert.equal(store.node(added.id), null);
  store.state.nodes = store.state.nodes.filter((n) => n.id !== 'c1');
  assert.equal(store.node('c1'), null);
  assert.equal(store.edge('e1').from, 'fw');
  store.removeEdge('e1');
  assert.equal(store.edge('e1'), null);
});

test('dragging a node redraws only its own links, in place', () => {
  const { store, renderer } = setup();
  const before = new Map([...renderer.edgeEls].filter(([id]) => id !== 'e4'));
  const oldPath = pathOf(renderer, 'e4');
  store.setPosition('c1', 900, 900); // c1 is linked by e4 only
  assert.notEqual(pathOf(renderer, 'e4'), oldPath);
  for (const [id, el] of before) assert.equal(renderer.edgeEls.get(id), el, `${id} was rebuilt`);
  assert.equal(document.getElementById('e').children.length, store.edges.length);
});

test('a group move redraws the links of the moved nodes', () => {
  const { store, renderer } = setup();
  const oldPath = pathOf(renderer, 'e6');
  const untouched = renderer.edgeEls.get('e1');
  store.moveNodes([{ id: 'c3', x: 0, y: 0 }], 500, 500);
  assert.notEqual(pathOf(renderer, 'e6'), oldPath);
  assert.equal(renderer.edgeEls.get('e1'), untouched);
});

test('ports in use are marked, and a selected link keeps its mark after a redraw', () => {
  const { store, renderer } = setup();
  const sw1 = renderer.nodeEls.get('sw1');
  const used = [...sw1.querySelectorAll('.port.used')].map((p) => Number(p.getAttribute('data-port')));
  assert.deepEqual(used, [1, 2, 3, 4, 5]);
  store.select({ kind: 'edge', id: 'e4' });
  renderer.applySelection();
  store.setPosition('c1', 100, 900);
  assert.ok(renderer.edgeEls.get('e4').classList.contains('sel'));
});

test('dragging on a large board stays fast', () => {
  const nodes = Array.from({ length: 2000 }, (_, i) => ({
    id: `n${i}`,
    type: 'client',
    x: (i % 50) * 260,
    y: Math.floor(i / 50) * 120,
  }));
  const edges = Array.from({ length: 5000 }, (_, i) => ({
    id: `e${i}`,
    from: `n${i % 2000}`,
    to: `n${(i * 7 + 1) % 2000}`,
  }));
  const { store } = setup(normalize({ kind: 'network', nodes, edges }));
  const started = performance.now();
  for (let step = 0; step < 50; step += 1) store.setPosition('n1', step * 8, step * 8);
  const perStep = (performance.now() - started) / 50;
  assert.ok(perStep < 20, `${perStep.toFixed(1)} ms per drag step`);
});
