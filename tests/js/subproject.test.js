import assert from 'node:assert/strict';
import { test } from 'node:test';
import { TYPES, typesOfKind } from '../../web/js/config.js';
import { runChecks } from '../../web/js/checks.js';
import { nodeSize, portCount } from '../../web/js/geometry.js';
import { copyNodes, pasteNodes } from '../../web/js/layout-ops.js';
import { newNode, normalize, sampleFor, sample } from '../../web/js/model.js';
import { Store } from '../../web/js/store.js';

const withSub = (board, child = 'abc123') => {
  const node = newNode('subproject', 400, 100, board.nodes);
  node.sub = { board: child };
  board.nodes.push(node);
  return node;
};

test('sub-project is offered on both kinds of board, with ports', () => {
  assert.ok(typesOfKind('backup').includes('subproject'));
  assert.ok(typesOfKind('network').includes('subproject'));
  assert.ok(!typesOfKind('backup').includes('switch'));
  const node = newNode('subproject', 0, 0, []);
  assert.equal(node.ports, TYPES.subproject.ports.default);
  assert.ok(nodeSize(node).h > 88); // taller than a plain node: it carries a strip of ports
  assert.equal(portCount({ type: 'subproject', ports: 500 }), 48);
});

test('normalize keeps a valid sub reference and drops malformed ones', () => {
  const board = normalize({
    nodes: [
      { id: 'a', type: 'subproject', sub: { board: 'abc-123_x' } },
      { id: 'b', type: 'subproject', sub: { board: '../etc' } },
      { id: 'c', type: 'subproject', sub: 'boh' },
      { id: 'd', type: 'client', sub: { board: 'abc123' } }, // only sub-project nodes can point to a board
    ],
  });
  assert.deepEqual(board.nodes[0].sub, { board: 'abc-123_x' });
  assert.equal(board.nodes[1].sub, undefined);
  assert.equal(board.nodes[2].sub, undefined);
  assert.equal(board.nodes[3].sub, undefined);
});

test('a board can be referenced by one node only: later duplicates lose it', () => {
  const board = normalize({
    nodes: [
      { id: 'a', type: 'subproject', sub: { board: 'same' } },
      { id: 'b', type: 'subproject', sub: { board: 'same' } },
      { id: 'c', type: 'subproject', sub: { board: 'other' } },
    ],
  });
  assert.deepEqual(
    board.nodes.map((n) => n.sub && n.sub.board),
    ['same', undefined, 'other'],
  );
});

test('copy, paste and duplicate never carry the sub reference', () => {
  const board = normalize(sampleFor('network'));
  const node = withSub(board);
  const clip = copyNodes(board, [node.id]);
  assert.equal(clip.nodes[0].sub.board, 'abc123'); // the clipboard can hold it...
  assert.equal(pasteNodes(clip, 10, 10).nodes[0].sub, undefined); // ...the paste never does
  const store = new Store(normalize(board));
  const copy = store.duplicateNode(node.id);
  assert.equal(copy.sub, undefined);
  assert.equal(store.node(node.id).sub.board, 'abc123');
  assert.equal(copy.type, 'subproject');
  assert.equal(copy.ports, node.ports);
});

test('links on sub-project ports work like on switches (several per port, first free port)', () => {
  const store = new Store(normalize(sampleFor('network')));
  const sub = store.addNode('subproject', 900, 700);
  const first = store.addEdge('c3', sub.id);
  const second = store.addEdge('c4', sub.id);
  assert.equal(first.tp, 1);
  assert.equal(second.tp, 2);
  store.setPortCount(sub.id, 1); // shrinking moves links to the last port
  assert.ok(store.edges.filter((e) => e.to === sub.id).every((e) => e.tp === 1));
});

test('a sub-project is a possible way out: no "no firewall path" or "no link" warnings for or because of it', () => {
  const board = normalize(sampleFor('network'));
  // an island of two clients that only reaches the rest through a sub-project
  const sub = withSub(board);
  const island = newNode('client', 800, 800, board.nodes);
  island.name = 'Isola';
  board.nodes.push(island);
  board.edges.push({ id: 'ex', from: island.id, fp: null, to: sub.id, tp: 1, label: '', note: '', vlans: [] });
  const texts = runChecks(normalize(board)).map((p) => p.text);
  assert.ok(!texts.some((t) => /Isola/.test(t)));
  // the unlinked container itself is not reported as having no link
  const alone = normalize(sampleFor('network'));
  withSub(alone);
  assert.ok(!runChecks(alone).some((p) => /Nuovo sotto-progetto|Sotto-progetto/.test(p.text)));
});

test('backup chain that ends in a sub-project is not reported as incomplete', () => {
  const board = normalize(sample());
  assert.deepEqual(runChecks(board), []);
  const src = newNode('source', 0, 900, board.nodes);
  src.name = 'Sorgente remota';
  const sub = newNode('subproject', 400, 900, board.nodes);
  sub.sub = { board: 'altra' };
  board.nodes.push(src, sub);
  board.edges.push({ id: 'ey', from: src.id, fp: null, to: sub.id, tp: 1, label: '', note: '', vlans: [] });
  assert.ok(!runChecks(normalize(board)).some((p) => /Sorgente remota/.test(p.text)));
});

test('sub info lives in the store, is separate from saved data, and does not reach the file', () => {
  const store = new Store(normalize(sampleFor('network')));
  const node = store.addNode('subproject', 0, 0);
  assert.equal(store.hasSubprojects, false);
  store.editNode(node.id, (n) => {
    n.sub = { board: 'xyz' };
  });
  assert.equal(store.hasSubprojects, true);
  let redraws = 0;
  store.on('nodes', () => {
    redraws += 1;
  });
  store.addSubInfo('xyz', { status: 'ok', name: 'Filiale' });
  store.setSubInfo({ xyz: { status: 'missing' } });
  assert.equal(redraws, 2);
  assert.equal(store.subInfo.get('xyz').status, 'missing');
  assert.equal(JSON.stringify(store.serialize()).includes('Filiale'), false);
  assert.deepEqual(store.serialize().nodes.find((n) => n.id === node.id).sub, { board: 'xyz' });
});

test('undo restores a removed link', () => {
  const store = new Store(normalize(sampleFor('network')));
  const node = store.addNode('subproject', 0, 0);
  store.editNode(node.id, (n) => {
    n.sub = { board: 'xyz' };
  });
  store.editNode(node.id, (n) => {
    delete n.sub;
  });
  assert.equal(store.node(node.id).sub, undefined);
  store.undo();
  assert.deepEqual(store.node(node.id).sub, { board: 'xyz' });
});

// ---- create a board from the sub-project panel -------------------------------

import { Api } from '../../web/js/api.js';

test('createBoard posts only name and kind', async () => {
  const calls = [];
  const api = new Api('/api/boards/', async (url, opts) => {
    calls.push({ url, opts });
    return { ok: true, status: 201, json: async () => ({ id: 'new1', name: 'Municipio', kind: 'network' }) };
  });
  const board = await api.createBoard('Municipio', 'network');
  assert.equal(board.id, 'new1');
  assert.equal(calls[0].url, '/api/boards/');
  assert.equal(calls[0].opts.method, 'POST');
  assert.deepEqual(JSON.parse(calls[0].opts.body), { name: 'Municipio', kind: 'network' });
});
