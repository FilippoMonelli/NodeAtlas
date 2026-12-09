import assert from 'node:assert/strict';
import { test } from 'node:test';
import { runChecks } from '../../web/js/checks.js';
import { firstFreePort, nodeSize, portAnchor, portCount } from '../../web/js/geometry.js';
import { emptyBoard, newNode, normalize, sampleFor } from '../../web/js/model.js';
import { route } from '../../web/js/board/route.js';
import { Store } from '../../web/js/store.js';

const networkStore = () => new Store(normalize(emptyBoard('network')));

test('kind survives normalize; unknown kinds fall back to backup', () => {
  assert.equal(normalize(emptyBoard('network')).kind, 'network');
  assert.equal(normalize({ kind: 'boh', nodes: [] }).kind, 'backup');
  assert.equal(normalize({ nodes: [] }).kind, 'backup'); // boards saved before network schemas existed
});

test('new network nodes get default ports; clients have none', () => {
  const sw = newNode('switch', 0, 0, []);
  assert.equal(sw.ports, 24);
  assert.equal(sw.fields.mgmt, 'Managed');
  assert.equal(newNode('firewall', 0, 0, []).ports, 4);
  assert.equal(newNode('ap', 0, 0, []).ports, 1);
  assert.equal(newNode('client', 0, 0, []).ports, undefined);
});

test('port count is clamped and the node grows with its ports', () => {
  assert.equal(portCount({ type: 'switch', ports: 500 }), 96);
  assert.equal(portCount({ type: 'switch', ports: 0 }), 1);
  assert.ok(nodeSize({ type: 'switch', ports: 48 }).h > nodeSize({ type: 'switch', ports: 8 }).h);
  assert.deepEqual(nodeSize({ type: 'client' }), { w: 236, h: 88 });
  assert.equal(portAnchor({ type: 'switch', ports: 8, x: 0, y: 0 }, 9), null);
  assert.ok(portAnchor({ type: 'switch', ports: 8, x: 100, y: 50 }, 1).x > 100);
});

test('a port can take several links; the same pair on different ports is allowed', () => {
  const store = networkStore();
  store.addNode('switch', 0, 0);
  store.addNode('switch', 400, 0);
  store.addNode('client', 0, 300);
  const [a, b, c] = store.nodes.map((n) => n.id);
  const first = store.addEdge(a, b, 1, 1);
  const lag = store.addEdge(a, b, 2, 2);
  assert.notEqual(first.id, lag.id);
  assert.equal(store.addEdge(a, b, 1, 1).id, first.id); // exact duplicate: same link
  store.addEdge(a, c, 1); // second link on port 1 of a
  assert.equal(store.edges.filter((e) => e.fp === 1).length, 2);
  assert.equal(store.edges.at(-1).tp, null); // clients have no ports
  const survived = normalize(JSON.parse(JSON.stringify(store.serialize())));
  assert.equal(survived.edges.length, 3);
});

test('links get the first free port when none is chosen', () => {
  const store = networkStore();
  store.addNode('switch', 0, 0);
  store.addNode('client', 0, 300);
  store.addNode('client', 300, 300);
  const [sw, c1, c2] = store.nodes.map((n) => n.id);
  assert.equal(store.addEdge(sw, c1).fp, 1);
  assert.equal(store.addEdge(sw, c2).fp, 2);
  assert.equal(firstFreePort(store.node(sw), store.edges), 3);
});

test('reducing the ports moves links off ports that disappear', () => {
  const store = networkStore();
  store.addNode('switch', 0, 0);
  store.addNode('client', 0, 300);
  const [sw, c] = store.nodes.map((n) => n.id);
  store.addEdge(sw, c, 20);
  store.setPortCount(sw, 8);
  assert.equal(store.node(sw).ports, 8);
  assert.equal(store.node(sw).portLabels.length, 8);
  assert.equal(store.edges[0].fp, 8);
});

test('viewers cannot change ports', () => {
  const store = networkStore();
  store.addNode('switch', 0, 0);
  const id = store.nodes[0].id;
  store.readOnly = true;
  store.setPortCount(id, 8);
  assert.equal(store.node(id).ports, 24);
});

test('edges start at the port', () => {
  const sw = { type: 'switch', ports: 8, x: 0, y: 0 };
  const client = { type: 'client', x: 600, y: 0 };
  const r = route(sw, client, 3, null);
  assert.deepEqual({ x: r.p1.x, y: r.p1.y }, portAnchor(sw, 3));
});

test('network checks: isolated devices, no path to firewall, unmanaged loop risk', () => {
  const board = normalize(sampleFor('network'));
  assert.deepEqual(runChecks(board), []);

  const lonely = structuredClone(board);
  lonely.nodes.push({ ...newNode('client', 0, 0, []), id: 'x1', name: 'Isolato' });
  assert.ok(runChecks(lonely).some((p) => p.id === 'x1' && /nessun collegamento/.test(p.text)));

  const cut = structuredClone(board);
  cut.edges = cut.edges.filter((e) => e.id !== 'e1'); // firewall <-> core switch
  assert.ok(runChecks(cut).some((p) => p.id === 'sw1' && /firewall/.test(p.text)));

  const loop = structuredClone(board);
  loop.edges.push({ id: 'e99', from: 'sw2', fp: 2, to: 'c4', tp: null, label: '', note: '' }); // port 2 now shared
  assert.ok(runChecks(loop).some((p) => p.id === 'sw2' && /loop/.test(p.text)));
});

// ---- more than one VLAN on a link --------------------------------------------

import { linkRows } from '../../web/js/inventory.js';
import { vlanTagText } from '../../web/js/board/edge-svg.js';

const twoVlans = () => ({
  kind: 'network',
  nodes: [newNode('switch', 0, 0, []), newNode('switch', 400, 0, [])].map((n, i) => ({ ...n, id: `s${i}` })),
  edges: [{ id: 'e1', from: 's0', to: 's1', fp: 1, tp: 1, label: '', note: '', vlans: ['10', '20', '99'] }],
  vlans: [
    { id: '10', name: 'Server', subnet: '', color: '#e11' },
    { id: '20', name: 'PC', subnet: '', color: '#1e1' },
  ],
});

test('a link keeps several VLANs; unknown ids and duplicates are dropped', () => {
  const b = normalize({ ...twoVlans(), edges: [{ ...twoVlans().edges[0], vlans: ['10', '20', '20', '99', ''] }] });
  assert.deepEqual(b.edges[0].vlans, ['10', '20']);
});

test('boards saved with the old single `vlan` are migrated to a list', () => {
  const old = twoVlans();
  delete old.edges[0].vlans;
  old.edges[0].vlan = '20';
  const b = normalize(old);
  assert.deepEqual(b.edges[0].vlans, ['20']);
  assert.equal('vlan' in b.edges[0], false);
  assert.deepEqual(normalize({ ...old, edges: [{ ...old.edges[0], vlan: '77' }] }).edges[0].vlans, []);
});

test('removing a VLAN from the board removes it from the links that carry it', () => {
  const store = new Store(normalize(twoVlans()));
  store.setVlans([{ id: '20', name: 'PC', subnet: '', color: '#1e1' }]);
  assert.deepEqual(store.edge('e1').vlans, ['20']);
  store.setVlans([]);
  assert.deepEqual(store.edge('e1').vlans, []);
});

test('the links CSV lists every VLAN of a link', () => {
  const rows = linkRows(normalize(twoVlans()));
  assert.equal(rows[1][5], '10 Server, 20 PC');
});

test('the tag on a multi-VLAN link lists the ids', () => {
  assert.equal(vlanTagText(['10', '20', '30']), 'VLAN 10, 20, 30');
});

test('radio link: its own network node, with no numbered ports, monitorable through its IP', async () => {
  const { TYPES, isMonitorable, typesOfKind } = await import('../../web/js/config.js');
  const { newNode, normalize } = await import('../../web/js/model.js');
  const { Store } = await import('../../web/js/store.js');
  assert.ok(typesOfKind('network').includes('radiolink') && !typesOfKind('backup').includes('radiolink'));
  assert.equal(TYPES.radiolink.ports, undefined);
  assert.ok(isMonitorable('radiolink'));
  // two radio links linked to each other, and each to a switch port: no port is taken on the radio side
  const store = new Store(normalize({ kind: 'network', nodes: [{ id: 'sw', type: 'switch', ports: 8 }], edges: [] }));
  const a = store.addNode('radiolink', 0, 0);
  const b = store.addNode('radiolink', 400, 0);
  assert.equal(newNode('radiolink', 0, 0, []).name, 'Nuovo ponte radio');
  const air = store.addEdge(a.id, b.id);
  const cable = store.addEdge('sw', a.id);
  assert.deepEqual([air.fp, air.tp, cable.fp, cable.tp], [null, null, 1, null]);
});
