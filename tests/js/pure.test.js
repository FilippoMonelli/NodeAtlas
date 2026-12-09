import assert from 'node:assert/strict';
import { test } from 'node:test';
import { runChecks } from '../../web/js/checks.js';
import { emptyBoard, normalize, sample } from '../../web/js/model.js';
import { assignLanes } from '../../web/js/calendar/layout.js';
import { eventsOn, occursOn } from '../../web/js/schedule.js';
import { Store } from '../../web/js/store.js';

test('schedule: daily, weekly and monthly (incl. last day)', () => {
  const monday = new Date(2026, 9, 5); // 5 Oct 2026 is a Monday
  assert.equal(occursOn({ freq: 'daily' }, monday), true);
  assert.equal(occursOn({ freq: 'weekly', days: [0] }, monday), true);
  assert.equal(occursOn({ freq: 'weekly', days: [6] }, monday), false);
  assert.equal(occursOn({ freq: 'monthly', monthDay: 'L' }, new Date(2026, 1, 28)), true);
  assert.equal(occursOn({ freq: 'monthly', monthDay: 31 }, new Date(2026, 1, 28)), true); // clamped
  assert.equal(occursOn({ freq: 'monthly', monthDay: 1 }, new Date(2026, 1, 2)), false);
});

test('eventsOn is sorted and respects hidden jobs', () => {
  const board = normalize(sample());
  const events = eventsOn(board.nodes, new Date(2026, 9, 4)); // Sunday
  assert.ok(events.length > 0);
  for (let i = 1; i < events.length; i += 1) assert.ok(events[i - 1].start <= events[i].start);
  const hidden = new Set(board.nodes.filter((n) => n.type === 'job').map((n) => n.id));
  assert.equal(eventsOn(board.nodes, new Date(2026, 9, 4), hidden).length, 0);
});

test('assignLanes puts overlapping events side by side', () => {
  const evs = assignLanes([
    { start: 60, dur: 120 },
    { start: 90, dur: 30 },
    { start: 300, dur: 30 },
  ]);
  assert.deepEqual(
    evs.map((e) => [e.lane, e.lanes]),
    [
      [0, 2],
      [1, 2],
      [0, 1],
    ],
  );
});

test('sample board passes the checks; an isolated source is reported', () => {
  const board = normalize(sample());
  assert.deepEqual(runChecks(board), []);
  board.edges = [];
  assert.ok(runChecks(board).length > 0);
});

test('store: edges follow nodes, undo/redo, delete removes edges', () => {
  const store = new Store(normalize(emptyBoard()));
  store.addNode('source', 0, 0);
  const a = store.nodes[0].id;
  store.addNode('job', 300, 0);
  const b = store.nodes[1].id;
  store.addEdge(a, b);
  assert.equal(store.edges.length, 1);
  store.setPosition(a, 40, 40);
  assert.equal(store.node(a).x, 40);
  store.undo();
  assert.equal(store.edges.length, 0);
  store.redo();
  assert.equal(store.edges.length, 1);
  store.select({ kind: 'node', id: b });
  store.deleteSelection();
  assert.equal(store.edges.length, 0);
  assert.equal(store.nodes.length, 1);
});
