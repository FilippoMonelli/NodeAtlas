import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  evaluate321,
  evaluateRpo,
  evaluateSpace,
  maxGapMinutes,
  overlapsOnRepo,
  runTimeline,
} from '../../web/js/analysis.js';
import { runChecks } from '../../web/js/checks.js';
import { inSubnet, parseCidr, parseIPv4 } from '../../web/js/netaddr.js';
import { normalize, sample, sampleFor } from '../../web/js/model.js';
import { formatDuration, parseDurationMinutes, parseSizeGb } from '../../web/js/units.js';

const MONDAY = new Date(2026, 9, 5);

test('sizes and durations typed by people are understood', () => {
  assert.equal(parseSizeGb('3,2 TB'), 3200);
  assert.equal(parseSizeGb('NAS 24TB RAID 6'), 24000);
  assert.equal(parseSizeGb('500 GB'), 500);
  assert.equal(parseSizeGb('tanto'), null);
  assert.equal(parseDurationMinutes('24 h'), 1440);
  assert.equal(parseDurationMinutes('4h'), 240);
  assert.equal(parseDurationMinutes('30 min'), 30);
  assert.equal(parseDurationMinutes('1 giorno'), 1440);
  assert.equal(parseDurationMinutes('2 gg'), 2880);
  assert.equal(parseDurationMinutes('1 settimana'), 10080);
  assert.equal(parseDurationMinutes('presto'), null);
  assert.equal(formatDuration(1560), '26 h');
});

test('IPv4 and subnets', () => {
  assert.notEqual(parseIPv4('192.168.1.10'), null);
  assert.equal(parseIPv4('192.168.1.300'), null);
  assert.equal(parseIPv4('192.168.1'), null);
  assert.equal(parseCidr('10.0.0.0/33'), null);
  assert.equal(inSubnet('192.168.10.25', '192.168.10.0/24'), true);
  assert.equal(inSubnet('192.168.11.25', '192.168.10.0/24'), false);
  assert.equal(inSubnet('10.1.2.3', '10.0.0.0/8'), true);
});

test('3-2-1 on the sample: two copies on different media, one offsite', () => {
  const board = normalize(sample());
  const rule = evaluate321(board, 'n1');
  assert.equal(rule.copies, 3);
  assert.equal(rule.media, 2);
  assert.equal(rule.offsite, true);
  assert.equal(rule.ok, true);
});

test('3-2-1 problems are reported: one copy, same medium, no offsite', () => {
  const board = normalize(sample());
  board.edges = board.edges.filter((e) => e.id !== 'e7' && e.id !== 'e8' && e.id !== 'e9'); // cut the offsite chain
  const rule = evaluate321(board, 'n1');
  assert.equal(rule.copies, 2);
  assert.equal(rule.offsite, false);
  const texts = runChecks(board)
    .map((p) => p.text)
    .join('\n');
  assert.match(texts, /Cluster Proxmox: 3-2-1, solo 2 copie/);

  const same = normalize(sample());
  same.nodes.find((n) => n.id === 'o1').fields.tech = 'NAS con RAID 6';
  assert.equal(evaluate321(same, 'n1').media, 1);
  assert.match(
    runChecks(same)
      .map((p) => p.text)
      .join('\n'),
    /stesso tipo di supporto/,
  );
});

test('RPO: compares the declared value with the real gaps', () => {
  const board = normalize(sample());
  const ok = evaluateRpo(board, 'n1', MONDAY);
  assert.equal(ok.declared, 1800);
  assert.equal(ok.ok, true);
  board.nodes.find((n) => n.id === 'n1').custom.find((c) => c.k === 'RPO').v = '12 h';
  const bad = evaluateRpo(board, 'n1', MONDAY);
  assert.equal(bad.ok, false);
  assert.ok(bad.gap > 12 * 60);
  assert.match(
    runChecks(board)
      .map((p) => p.text)
      .join('\n'),
    /RPO dichiarato 12 h/,
  );
  board.nodes.find((n) => n.id === 'n1').custom = [];
  assert.equal(evaluateRpo(board, 'n1', MONDAY), null); // nothing declared, nothing to check
});

test('timeline and gaps', () => {
  const board = normalize(sample());
  const runs = runTimeline(board.nodes, new Set(['j3']), 10, MONDAY); // daily at 01:00
  assert.equal(runs.length, 10);
  assert.equal(maxGapMinutes(runs), 1440);
  assert.equal(maxGapMinutes(runs.slice(0, 1)), null);
});

test('overlapping jobs on one repository are found', () => {
  const board = normalize(sample());
  assert.deepEqual(overlapsOnRepo(board, 'r1', MONDAY), []);
  // Move the Sunday full so it runs into the 23:30 incremental of the file server.
  const vm = board.nodes.find((n) => n.id === 'j1');
  vm.schedules[1].time = '21:00';
  const overlaps = overlapsOnRepo(board, 'r1', MONDAY);
  assert.equal(overlaps.length, 1);
  assert.deepEqual([overlaps[0].a.id, overlaps[0].b.id].sort(), ['j1', 'j2']);
});

test('space: data reaching a repository against its capacity', () => {
  const board = normalize(sample());
  const space = evaluateSpace(board, 'r1');
  assert.equal(space.dataGb, 5000); // 3.2 TB + 1.8 TB
  assert.equal(space.capacityGb, 24000);
  board.nodes.find((n) => n.id === 'r1').fields.cap = '4 TB';
  assert.match(
    runChecks(board)
      .map((p) => p.text)
      .join('\n'),
    /NAS di sede: i dati collegati .* superano la capacità/,
  );
  board.nodes.find((n) => n.id === 'r1').fields.cap = '6 TB';
  assert.match(
    runChecks(board)
      .map((p) => p.text)
      .join('\n'),
    /poco margine/,
  );
  assert.equal(evaluateSpace(board, 'j1'), null);
});

test('network: duplicate and invalid IP addresses', () => {
  const board = normalize(sampleFor('network'));
  assert.deepEqual(runChecks(board), []);
  board.nodes.find((n) => n.id === 'c2').fields.ip = '192.168.1.10'; // same as Server gestionale
  const texts = runChecks(board).map((p) => p.text);
  assert.equal(texts.filter((t) => /192\.168\.1\.10 già usato/.test(t)).length, 2);
  board.nodes.find((n) => n.id === 'c2').fields.ip = '192.168.1.999';
  assert.ok(runChecks(board).some((p) => /non è valido/.test(p.text)));
});

test('VLANs: normalized, cleaned from links, subnet checks on clients', () => {
  const board = normalize(sampleFor('network'));
  assert.equal(board.vlans.length, 2);
  assert.deepEqual(board.edges.find((e) => e.id === 'e4').vlans, ['10']);
  assert.deepEqual(runChecks(board), []);
  // IP outside the subnet of its VLAN
  board.nodes.find((n) => n.id === 'c3').fields.ip = '192.168.30.5';
  assert.match(
    runChecks(board)
      .map((p) => p.text)
      .join('\n'),
    /fuori dalla subnet 192\.168\.20\.0\/24 della VLAN 20/,
  );
  // VLAN not defined
  board.nodes.find((n) => n.id === 'c3').fields.ip = '192.168.20.31';
  board.nodes.find((n) => n.id === 'c3').fields.vlan = '99';
  assert.match(
    runChecks(board)
      .map((p) => p.text)
      .join('\n'),
    /VLAN 99 non è tra quelle definite/,
  );
  // duplicates dropped, unknown VLAN on a link removed, colours filled in
  const raw = normalize({ ...board, vlans: [{ id: '10' }, { id: '10', name: 'dup' }, { id: '' }] });
  assert.equal(raw.vlans.length, 1);
  assert.match(raw.vlans[0].color, /^#[0-9a-f]{6}$/i);
  assert.deepEqual(raw.edges.find((e) => e.id === 'e6').vlans, []); // VLAN 20 no longer exists
});

test('zones: normalized, carry the nodes inside, undoable, serialized', async () => {
  const { Store } = await import('../../web/js/store.js');
  const board = normalize(sampleFor('network'));
  board.zones = [{ id: 'z1', name: 'CED', x: 0, y: 400, w: 700, h: 400 }, { id: 'z1', w: 10, h: 10 }, null];
  const clean = normalize(board);
  assert.equal(clean.zones.length, 2);
  assert.notEqual(clean.zones[0].id, clean.zones[1].id);
  assert.ok(clean.zones[1].w >= 160 && clean.zones[1].h >= 100);

  const store = new Store(normalize({ ...board, zones: [{ id: 'z1', name: 'CED', x: 0, y: 500, w: 700, h: 300 }] }));
  const inside = store.nodesInZone('z1').map((n) => n.id);
  assert.ok(inside.includes('c1') && inside.includes('c2'));
  assert.ok(!inside.includes('c3'));

  const c1 = store.node('c1');
  const before = { x: c1.x, y: c1.y };
  const carried = store.nodesInZone('z1').map((n) => ({ id: n.id, x: n.x, y: n.y }));
  store.moveZone('z1', 48, 548, carried, { x: 0, y: 500 });
  store.commit('zdragz1');
  assert.deepEqual({ x: c1.x, y: c1.y }, { x: before.x + 48, y: before.y + 48 });
  assert.deepEqual(
    store.serialize().zones.map((z) => [z.x, z.y]),
    [[48, 548]],
  );

  store.undo();
  assert.deepEqual({ x: store.node('c1').x, y: store.node('c1').y }, before);
  assert.equal(store.zone('z1').x, 0);

  store.select({ kind: 'zone', id: 'z1' });
  store.deleteSelection();
  assert.equal(store.state.zones.length, 0);
  assert.equal(store.nodes.length, board.nodes.length); // nodes stay
});

test('VLANs and zones go through serialize and undo', async () => {
  const { Store } = await import('../../web/js/store.js');
  const store = new Store(normalize(sampleFor('network')));
  store.setVlans([{ id: '30', name: 'Ospiti', subnet: '10.0.30.0/24' }]);
  assert.equal(store.serialize().vlans[0].id, '30');
  store.undo();
  assert.equal(store.state.vlans.length, 2);
});
