// Patch cords between two ports of the same panel; inside a sub-project, the ports of the level above and the
// copies of the parent's nodes (kept by the server, see boards/mirror.py).

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { JSDOM } from 'jsdom';

const dom = new JSDOM(
  '<!doctype html><html lang="it"><body><svg><g id="z"></g><g id="e"></g><g id="n"></g></svg><div id="insp"></div></body></html>',
  { url: 'http://localhost/', pretendToBeVisual: true },
);
Object.assign(globalThis, { window: dom.window, document: dom.window.document, HTMLElement: dom.window.HTMLElement });

const { BoardRenderer } = await import('../../web/js/board/render.js');
const { route } = await import('../../web/js/board/route.js');
const { runChecks } = await import('../../web/js/checks.js');
const { TYPES, isManaged, typesOfKind } = await import('../../web/js/config.js');
const { nodeSize, portAnchor } = await import('../../web/js/geometry.js');
const { createInspector } = await import('../../web/js/inspector/index.js');
const { copyNodes, pasteNodes } = await import('../../web/js/layout-ops.js');
const { normalize } = await import('../../web/js/model.js');
const { Store } = await import('../../web/js/store.js');

const panel = (id, extra) => ({ id, type: 'patchpanel', name: id, x: 0, y: 0, ports: 24, ...extra });
const cord = (id, from, fp, to, tp) => ({ id, from, fp, to, tp });

// ---------------------------------------------------------------- patch cords on the same panel

test('a patch panel keeps a link between two of its own ports; other nodes and the same port do not', () => {
  const board = normalize({
    kind: 'network',
    nodes: [panel('pp'), { id: 'sw', type: 'switch', ports: 8 }, { id: 'pc', type: 'client' }],
    edges: [
      cord('ok', 'pp', 1, 'pp', 13),
      cord('back', 'pp', 13, 'pp', 1), // the same cord named the other way round
      cord('same', 'pp', 2, 'pp', 2),
      cord('noport', 'pp', 3, 'pp', null),
      cord('outside', 'pp', 4, 'pp', 99),
      cord('switch', 'sw', 1, 'sw', 2),
      cord('client', 'pc', null, 'pc', null),
    ],
  });
  assert.deepEqual(
    board.edges.map((e) => e.id),
    ['ok'],
  );
});

test('the store links two ports of a patch panel, once, and refuses other self links', () => {
  const store = new Store(
    normalize({ kind: 'network', nodes: [panel('pp'), { id: 'sw', type: 'switch', ports: 8 }], edges: [] }),
  );
  const edge = store.addEdge('pp', 'pp', 1, 5);
  assert.deepEqual([edge.from, edge.fp, edge.to, edge.tp], ['pp', 1, 'pp', 5]);
  assert.equal(store.addEdge('pp', 'pp', 5, 1), edge); // the same cord
  assert.equal(store.addEdge('pp', 'pp', 2, 2), null);
  assert.equal(store.addEdge('pp', 'pp', 2, null), null);
  assert.equal(store.addEdge('sw', 'sw', 1, 2), null);
  assert.equal(store.edges.length, 1);
  // fewer ports: a cord whose two ends would land on the same port goes away
  store.addEdge('pp', 'pp', 2, 3);
  store.setPortCount('pp', 2);
  assert.deepEqual(
    store.edges.map((e) => [e.fp, e.tp]),
    [[1, 2]],
  );
});

test('a patch cord is drawn as a loop below the panel, from port to port', () => {
  const node = { ...panel('pp'), x: 100, y: 50 };
  const r = route(node, node, 2, 9);
  assert.deepEqual(r.p1, portAnchor(node, 2));
  assert.deepEqual(r.p2, portAnchor(node, 9));
  assert.ok(r.c1.y > node.y + nodeSize(node).h && r.c2.y > node.y + nodeSize(node).h);
  assert.ok(r.midY > node.y + nodeSize(node).h);
});

// ---------------------------------------------------------------- inside a sub-project

const child = () =>
  normalize({
    kind: 'network',
    nodes: [
      { id: 'u3', type: 'uplink', uplink: 3, name: 'WAN', x: -320, y: 0 },
      { id: 'm1', type: 'firewall', name: 'Firewall', ports: 4, mirror: { node: 'fw' }, x: -640, y: 0 },
      { id: 'sw', type: 'switch', name: 'Core', ports: 8, x: 0, y: 0 },
    ],
    edges: [
      { id: 'a1', from: 'm1', fp: 2, to: 'u3', tp: null, label: 'Trunk', auto: true },
      { id: 'own', from: 'u3', to: 'sw', tp: 1 },
    ],
  });

test('normalize keeps the ports of the level above, the copies and their links', () => {
  const board = child();
  assert.equal(board.nodes.find((n) => n.id === 'u3').uplink, 3);
  assert.deepEqual(board.nodes.find((n) => n.id === 'm1').mirror, { node: 'fw' });
  assert.equal(board.edges.find((e) => e.id === 'a1').auto, true);
  assert.equal(board.edges.find((e) => e.id === 'own').auto, undefined);
  const junk = normalize({
    nodes: [
      { id: 'x', type: 'uplink' },
      { id: 'y', type: 'uplink', uplink: 0 },
      { id: 'z', type: 'client', mirror: { node: '../x' } },
    ],
  });
  assert.deepEqual(
    junk.nodes.map((n) => n.id),
    ['z'],
  );
  assert.equal(junk.nodes[0].mirror, undefined);
});

test('the port of the level above is never offered in the palette', () => {
  assert.ok(!typesOfKind('network').includes('uplink') && !typesOfKind('backup').includes('uplink'));
  assert.ok(TYPES.uplink && isManaged({ type: 'uplink' }) && isManaged({ type: 'client', mirror: { node: 'a' } }));
  assert.ok(!isManaged({ type: 'client' }));
});

test('ports of the level above, copies and their links are not deleted here', () => {
  const store = new Store(child());
  store.select({ kind: 'node', id: 'u3' });
  assert.equal(store.deleteSelection(), false);
  store.select({ kind: 'node', id: 'm1' });
  assert.equal(store.deleteSelection(), false);
  store.select({ kind: 'edge', id: 'a1' });
  assert.equal(store.deleteSelection(), false);
  store.removeEdge('a1');
  assert.equal(store.edges.length, 2);
  // in a multiple selection the others go, they stay
  store.selectMany(['u3', 'm1', 'sw']);
  assert.equal(store.deleteSelection(), true);
  assert.deepEqual(
    store.nodes.map((n) => n.id),
    ['u3', 'm1'],
  );
  assert.deepEqual(
    store.edges.map((e) => e.id),
    ['a1'],
  );
});

test('copy and paste make plain nodes: no copy marker, no port of the level above, no kept link', () => {
  const board = child();
  const { nodes, edges } = pasteNodes(copyNodes(board, ['u3', 'm1', 'sw']), 10, 10);
  assert.deepEqual(
    nodes.map((n) => n.type),
    ['firewall', 'switch'],
  );
  assert.ok(nodes.every((n) => !n.mirror));
  assert.ok(edges.every((e) => !e.auto));
});

test('checks: a port of the level above counts as the way out, like a sub-project', () => {
  const board = child();
  board.nodes.push({ id: 'fw2', type: 'firewall', name: 'FW interno', ports: 4, x: 0, y: 400 });
  const texts = runChecks(board).map((p) => p.text);
  assert.ok(!texts.some((s) => s.startsWith('WAN')));
  assert.ok(!texts.some((s) => s.startsWith('Core')), texts.join('\n'));
});

test('ticking a port of the sub-project node, and fewer ports untick what no longer exists', () => {
  const store = new Store(
    normalize({ kind: 'network', nodes: [{ id: 's', type: 'subproject', ports: 8 }], edges: [] }),
  );
  store.setExposed('s', 6, true);
  store.setExposed('s', 2, true);
  store.setExposed('s', 2, true);
  assert.deepEqual(store.node('s').exposed, [2, 6]);
  store.setPortCount('s', 4);
  assert.deepEqual(store.node('s').exposed, [2]);
  store.setExposed('s', 2, false);
  assert.deepEqual(store.node('s').exposed, []);
  assert.deepEqual(
    normalize({ nodes: [{ id: 's', type: 'subproject', ports: 4, exposed: [9, 1, '3', 1, 'x'] }] }).nodes[0].exposed,
    [1, 3],
  );
});

// ---------------------------------------------------------------- drawing and panels

function setup(board, parent = { id: 'P', name: 'Sede', node: 'S', canEdit: true }) {
  const store = new Store(board);
  store.parent = parent;
  store.boardHref = (id, node = '') => `/b/${id}/${node ? `#node=${node}` : ''}`;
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
  renderer.renderAll();
  return { store, renderer };
}

test('drawing: copies say so, ports of the level above show their number, kept links are dashed', () => {
  const { renderer } = setup(child());
  const copy = renderer.nodeEls.get('m1');
  assert.ok(copy.classList.contains('is-copy'));
  assert.match(copy.querySelector('.t-kind').textContent, /FIREWALL · COPIA/);
  const port = renderer.nodeEls.get('u3');
  assert.equal(port.querySelector('.t-name').textContent, 'WAN');
  assert.match(port.querySelector('.t-sub').textContent, /Porta 3/);
  assert.match(port.querySelector('.t-meta').textContent, /Sede/);
  assert.ok(renderer.edgeEls.get('a1').classList.contains('edge-auto'));
  assert.ok(!renderer.edgeEls.get('own').classList.contains('edge-auto'));
});

test('drawing: a port of the sub-project node tells what is linked to it inside', () => {
  const board = normalize({
    kind: 'network',
    nodes: [{ id: 's', type: 'subproject', ports: 4, sub: { board: 'child1' } }],
    edges: [],
  });
  const { store, renderer } = setup(board, null);
  store.setSubInfo({
    child1: {
      status: 'ok',
      name: 'Filiale',
      nodes: 3,
      edges: 2,
      can_edit: true,
      ports: { 3: [{ name: 'Core', type: 'switch', port: 1 }] },
    },
  });
  renderer.renderAll();
  const title = renderer.nodeEls.get('s').querySelector('.port[data-port="3"] title').textContent;
  assert.match(title, /dentro: Core \(p\.1\)/);
});

test('panels: a copy explains itself and is read-only when the parent cannot be edited', () => {
  const { store } = setup(child(), { id: 'P', name: 'Sede', node: 'S', canEdit: false });
  const el = document.getElementById('insp');
  createInspector({ el, store, focusNode() {}, api: null });
  store.select({ kind: 'node', id: 'm1' });
  assert.match(el.textContent, /Copia di un nodo di «Sede»/);
  assert.equal(el.querySelector('#f-name').disabled, true);
  assert.equal(el.querySelector('a.btn').getAttribute('href'), '/b/P/#node=fw');
  assert.ok(![...el.querySelectorAll('button')].some((b) => b.textContent === 'Elimina nodo'));

  store.select({ kind: 'node', id: 'u3' });
  assert.match(el.textContent, /Porta 3 del nodo sotto-progetto in «Sede»/);
  store.select({ kind: 'edge', id: 'a1' });
  assert.match(el.textContent, /rispecchia quello del progetto padre/);
  assert.ok(![...el.querySelectorAll('button')].some((b) => b.textContent === 'Elimina collegamento'));
});

test('panels: the sub-project node lists its ports, ticks the used ones and shows what is inside', () => {
  const board = normalize({
    kind: 'network',
    nodes: [
      { id: 's', type: 'subproject', ports: 4, exposed: [2], sub: { board: 'child1' } },
      { id: 'fw', type: 'firewall', name: 'Firewall', ports: 4 },
    ],
    edges: [{ id: 'e1', from: 'fw', fp: 1, to: 's', tp: 3 }],
  });
  const { store } = setup(board, null);
  store.setSubInfo({
    child1: {
      status: 'ok',
      name: 'Filiale',
      nodes: 1,
      edges: 0,
      can_edit: true,
      ports: { 3: [{ name: 'Core', type: 'switch', port: 5 }] },
    },
  });
  const el = document.getElementById('insp');
  createInspector({ el, store, focusNode() {}, api: null });
  store.select({ kind: 'node', id: 's' });
  const boxes = [...el.querySelectorAll('.xport input[type=checkbox]')];
  assert.deepEqual(
    boxes.map((b) => [b.checked, b.disabled]),
    [
      [false, false],
      [true, false],
      [true, true],
      [false, false],
    ],
  );
  const third = el.querySelectorAll('.xport')[2].textContent;
  assert.match(third, /Fuori: Firewall \(p\.1\)/);
  assert.match(third, /Dentro: Core \(p\.5\)/);
  boxes[3].checked = true;
  boxes[3].dispatchEvent(new window.Event('change'));
  assert.deepEqual(store.node('s').exposed, [2, 4]);
});
