// Monitoring data on the board and nodes added in bulk: the parts of the model and the store the scan builds on.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { H, W, isMonitorable } from '../../web/js/config.js';
import { emptyBoard, normalize, normalizeMonitor } from '../../web/js/model.js';
import { gridBelow } from '../../web/js/placement.js';
import { Store } from '../../web/js/store.js';

const networkStore = () => new Store(normalize(emptyBoard('network')));

test('normalizeMonitor keeps only valid checks', () => {
  assert.equal(normalizeMonitor(null), null);
  assert.equal(normalizeMonitor({ method: 'smtp' }), null);
  assert.deepEqual(normalizeMonitor({ method: 'ping', port: 80, path: '/x' }), { method: 'ping' });
  assert.deepEqual(normalizeMonitor({ method: 'tcp', port: '22' }), { method: 'tcp', port: 22 });
  assert.deepEqual(normalizeMonitor({ method: 'tcp', port: 70000 }), { method: 'tcp' });
  assert.deepEqual(normalizeMonitor({ method: 'https', port: 8443, path: '/health' }), {
    method: 'https',
    port: 8443,
    path: '/health',
  });
  assert.deepEqual(normalizeMonitor({ method: 'http', path: 'no-slash' }), { method: 'http' });
  assert.deepEqual(normalizeMonitor({ method: 'http', path: '/a b' }), { method: 'http' });
});

test('monitoring is kept only on network devices that have an IP address', () => {
  assert.ok(isMonitorable('client') && isMonitorable('switch') && isMonitorable('server'));
  assert.ok(
    !isMonitorable('internet') &&
      !isMonitorable('patchpanel') &&
      !isMonitorable('source') &&
      !isMonitorable('subproject'),
  );
  const board = normalize({
    kind: 'network',
    nodes: [
      { id: 'a', type: 'client', monitor: { method: 'ping' } },
      { id: 'b', type: 'patchpanel', monitor: { method: 'ping' } },
      { id: 'c', type: 'client', monitor: { method: 'bogus' } },
    ],
  });
  assert.deepEqual(
    board.nodes.map((n) => n.monitor || null),
    [{ method: 'ping' }, null, null],
  );
});

test('gridBelow puts new nodes under the existing ones, without overlap', () => {
  assert.deepEqual(gridBelow([], 1), [{ x: 40, y: 40 }]);
  const existing = [
    { type: 'client', x: 98, y: 200 },
    { type: 'client', x: 400, y: 300 },
  ];
  const spots = gridBelow(existing, 9);
  assert.equal(spots.length, 9);
  const bottom = 300 + H;
  assert.ok(spots.every((p) => p.y > bottom));
  assert.equal(Math.min(...spots.map((p) => p.x)), 96); // snapped to the grid
  assert.equal(new Set(spots.map((p) => `${p.x},${p.y}`)).size, 9);
  assert.equal(spots[4].y > spots[0].y, true); // fifth node starts the second row
  assert.ok(spots[1].x - spots[0].x >= W);
});

test('addDiscovered creates all nodes in one undo step and selects them', () => {
  const store = networkStore();
  store.addNode('client', 40, 40);
  const created = store.addDiscovered([
    {
      type: 'client',
      name: 'pc1',
      fields: { ip: '192.168.1.5', ctype: 'PC fisso' },
      custom: [{ k: 'Servizi rilevati', v: '445/tcp' }],
      monitor: { method: 'ping' },
      notes: 'x',
    },
    { type: 'switch', name: 'sw', fields: { ip: '192.168.1.2' }, monitor: { method: 'https', port: 443, path: '/' } },
    { type: 'patchpanel', name: 'pp', fields: {}, monitor: { method: 'ping' } },
  ]);
  assert.equal(created.length, 3);
  assert.equal(store.nodes.length, 4);
  assert.equal(created[0].fields.ip, '192.168.1.5');
  assert.deepEqual(created[0].monitor, { method: 'ping' });
  assert.equal(created[0].custom[0].k, 'Servizi rilevati');
  assert.equal(created[2].monitor, undefined); // not a monitorable type
  assert.equal(created[1].ports, 24); // defaults of the type are kept
  assert.deepEqual(store.selection, { kind: 'multi', ids: created.map((n) => n.id) });
  assert.ok(created.every((n) => n.y > 40 + H));
  store.undo();
  assert.equal(store.nodes.length, 1);
});

test('addDiscovered does nothing on a read-only board', () => {
  const store = networkStore();
  store.readOnly = true;
  assert.deepEqual(store.addDiscovered([{ type: 'client', name: 'x', fields: {} }]), []);
  assert.equal(store.nodes.length, 0);
});

test('live status lives in the store and never reaches the saved board', () => {
  const store = networkStore();
  const node = store.addNode('client', 0, 0);
  let fired = 0;
  store.on('status', () => {
    fired += 1;
  });
  store.setLiveStatus({ [node.id]: { state: 'up', latency_ms: 3.2 } });
  assert.equal(fired, 1);
  assert.equal(store.liveStatus.get(node.id).state, 'up');
  assert.ok(!JSON.stringify(store.serialize()).includes('latency'));
});
