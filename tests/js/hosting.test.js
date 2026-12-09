// Hosting: VMs, containers and services embedded in the server that runs them (geometry.js, store.js).

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { JSDOM } from 'jsdom';
import {
  HOSTED_PAD,
  ROW_H,
  baseHeight,
  canEmbed,
  isEmbedded,
  layoutHosting,
  nodeSize,
  portAnchor,
} from '../../web/js/geometry.js';
import { emptyBoard, normalize } from '../../web/js/model.js';
import { Store } from '../../web/js/store.js';

const board = (nodes, edges = []) => normalize({ ...emptyBoard('network'), nodes, edges });
const server = (id, extra = {}) => ({ id, type: 'server', name: id, x: 100, y: 100, ports: 2, fields: {}, ...extra });

test('which types can be embedded where', () => {
  const nodes = [
    server('s'),
    { id: 'v', type: 'vm' },
    { id: 'c', type: 'container' },
    { id: 'x', type: 'service' },
    { id: 'sw', type: 'switch' },
    server('virt', { host: 's' }),
  ];
  const by = Object.fromEntries(nodes.map((n) => [n.id, n]));
  assert.ok(canEmbed(nodes, by.v, by.s) && canEmbed(nodes, by.c, by.s) && canEmbed(nodes, by.x, by.s));
  assert.ok(canEmbed(nodes, by.c, by.v) && canEmbed(nodes, by.x, by.c));
  assert.ok(!canEmbed(nodes, by.v, by.c) && !canEmbed(nodes, by.sw, by.s) && !canEmbed(nodes, by.v, by.x));
  assert.ok(canEmbed(nodes, by.c, by.virt) && !canEmbed(nodes, by.s, by.virt)); // a virtual server hosts like a VM
  assert.ok(!canEmbed(nodes, by.s, by.s));
});

test('guests are stacked inside their host, which grows to contain them', () => {
  const data = board([
    server('s'),
    { id: 'v', type: 'vm', name: 'V', host: 's', y: 900 },
    { id: 'svc', type: 'service', name: 'S', host: 'v' },
    { id: 'c', type: 'container', name: 'C', host: 's', y: 10 },
  ]);
  layoutHosting(data.nodes);
  const by = Object.fromEntries(data.nodes.map((n) => [n.id, n]));
  const free = nodeSize({ ...server('alone') }).h;
  assert.ok(isEmbedded(by.v) && isEmbedded(by.svc) && !isEmbedded(by.s));
  assert.equal(by.c.y < by.v.y, true); // ordered by their previous position: the container was higher
  for (const guest of [by.v, by.c]) {
    assert.equal(guest.x, by.s.x + HOSTED_PAD);
    assert.ok(guest.y >= by.s.y + baseHeight(by.s) && guest.y + nodeSize(guest).h <= by.s.y + nodeSize(by.s).h);
  }
  assert.ok(nodeSize(by.v).h > ROW_H && nodeSize(by.svc).h === ROW_H); // the VM contains its service
  assert.ok(nodeSize(by.s).h > free);
  assert.equal(portAnchor(by.s, 1) !== null, true); // the host keeps its network cards...
  assert.equal(nodeSize(by.s).w, 236);
});

test('normalize drops impossible hosts; the saved board carries only `host`', () => {
  const data = board([
    server('s'),
    { id: 'a', type: 'vm', host: 'missing' },
    { id: 'b', type: 'switch', host: 's' },
    { id: 'c', type: 'vm', host: 'd' },
    { id: 'd', type: 'vm', host: 'c' },
    { id: 'ok', type: 'vm', host: 's' },
  ]);
  const hosts = Object.fromEntries(data.nodes.map((n) => [n.id, n.host]));
  assert.deepEqual(hosts, { s: undefined, a: undefined, b: undefined, c: undefined, d: undefined, ok: 's' });
  const saved = JSON.parse(JSON.stringify(new Store(data).serialize()));
  assert.deepEqual(
    Object.keys(saved.nodes.find((n) => n.id === 'ok')).sort(),
    Object.keys(data.nodes.find((n) => n.id === 'ok')).sort(),
  );
});

test('store: embed by id, add a guest, free it beside its host; one undo step each', () => {
  const store = new Store(board([server('s'), { id: 'v', type: 'vm', name: 'VM', x: 900, y: 900 }]));
  assert.ok(store.setHost('v', 's'));
  assert.equal(store.node('v').host, 's');
  assert.equal(store.node('v').x, 100 + HOSTED_PAD);
  const svc = store.addEmbedded('v', 'service');
  assert.equal(svc.host, 'v');
  assert.deepEqual(store.selection, { kind: 'node', id: svc.id });
  assert.equal(store.addEmbedded(svc.id, 'vm'), null); // a service hosts nothing
  assert.equal(store.setHost('s', 'v'), false); // no loops
  store.setHost('v', null, { beside: true });
  assert.equal(store.node('v').host, undefined);
  assert.ok(store.node('v').x >= 100 + 236); // to the right of the server
  assert.equal(store.node(svc.id).host, 'v'); // its own guest stays with it
  store.undo();
  assert.equal(store.node('v').host, 's');
});

test('moving a host carries its guests; deleting it leaves them free', () => {
  const store = new Store(
    board([server('s'), { id: 'v', type: 'vm', host: 's' }, { id: 'x', type: 'service', host: 'v' }]),
  );
  const before = { v: { ...store.node('v') }, x: { ...store.node('x') } };
  store.setPosition('s', 400, 300);
  assert.equal(store.node('v').x - before.v.x, 300);
  assert.equal(store.node('x').y - before.x.y, 200);
  store.moveNodes([{ id: 's', x: 400, y: 300 }], 10, 10);
  assert.equal(store.node('x').x - before.x.x, 310);
  store.select({ kind: 'node', id: 's' });
  store.deleteSelection();
  assert.equal(store.node('v').host, undefined);
  assert.equal(store.node('x').host, 'v');
});

test('copying a server copies what it hosts; a guest copied alone is free', () => {
  const store = new Store(board([server('s'), { id: 'v', type: 'vm', name: 'V', host: 's' }]));
  store.select({ kind: 'node', id: 's' });
  store.duplicateSelection();
  const copies = store.nodes.filter((n) => !['s', 'v'].includes(n.id));
  assert.equal(copies.length, 2);
  const copyServer = copies.find((n) => n.type === 'server');
  assert.equal(copies.find((n) => n.type === 'vm').host, copyServer.id);
  store.select({ kind: 'node', id: 'v' });
  store.duplicateSelection();
  const loneCopy = store.nodes.find((n) => n.type === 'vm' && !['v'].includes(n.id) && n.host !== copyServer.id);
  assert.equal(loneCopy.host, undefined);
});

test('the board draws guests as rows on top of their host', async () => {
  const dom = new JSDOM(
    '<!doctype html><html lang="it"><body><svg><g id="z"></g><g id="e"></g><g id="n"></g></svg></body></html>',
  );
  Object.assign(globalThis, { window: dom.window, document: dom.window.document });
  const { BoardRenderer } = await import('../../web/js/board/render.js');
  const store = new Store(
    board([{ id: 'v', type: 'vm', name: 'VM', host: 's' }, server('s')], [{ id: 'e1', from: 'v', to: 's' }]),
  );
  const $ = (id) => document.getElementById(id);
  const renderer = new BoardRenderer({
    store,
    layerZones: $('z'),
    layerEdges: $('e'),
    layerNodes: $('n'),
    onNodeDown() {},
    onEdgeDown() {},
  });
  renderer.renderAll();
  const order = [...$('n').children].map((el) => el.getAttribute('data-id'));
  assert.deepEqual(order, ['s', 'v']); // the host first, its guest on top
  assert.ok($('n').querySelector('[data-id="v"]').classList.contains('embedded'));
  assert.ok($('n').querySelector('[data-id="s"] .hosted-area'));
  assert.equal($('n').querySelector('[data-id="s"] .port') !== null, true);
  assert.equal($('e').children.length, 1);
});

test('layout reports what moved, and nothing when nothing changed', () => {
  const nodes = board([server('s'), { id: 'v', type: 'vm', host: 's' }]).nodes;
  layoutHosting(nodes);
  assert.equal(layoutHosting(nodes).size, 0);
  nodes[0].x += 50;
  assert.deepEqual([...layoutHosting(nodes)], ['v']); // the guest follows its host
});
