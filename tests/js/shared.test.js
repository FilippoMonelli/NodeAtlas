import assert from 'node:assert/strict';
import { test } from 'node:test';
import { JSDOM } from 'jsdom';

const dom = new JSDOM('<!doctype html><html lang="it"><body></body></html>', { url: 'http://localhost/' });
Object.assign(globalThis, { window: dom.window, document: dom.window.document, HTMLElement: dom.window.HTMLElement });

const { MONITOR_PATH, normalize, normalizeMonitor, sampleFor } = await import('../../web/js/model.js');
const { Persistence } = await import('../../web/js/persistence.js');
const { Store } = await import('../../web/js/store.js');
const { boardPicker } = await import('../../web/js/inspector/widgets.js');

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

test('duplicating a node is a paste: 48 px off, same name, new ids, one undo step', () => {
  const store = new Store(normalize(sampleFor('backup')));
  const job = store.state.nodes.find((n) => n.type === 'job');
  const before = store.state.nodes.length;
  const copy = store.duplicateNode(job.id);
  assert.equal(store.state.nodes.length, before + 1);
  assert.notEqual(copy.id, job.id);
  assert.equal(copy.name, job.name);
  assert.deepEqual([copy.x - job.x, copy.y - job.y], [48, 48]);
  assert.ok(copy.schedules.every((s, i) => s.id !== job.schedules[i].id));
  assert.deepEqual(store.selectedNodeIds, [copy.id]);
  store.undo();
  assert.equal(store.state.nodes.length, before);
});

test('the monitor path follows the server rule (scan_logic.PATH_RE)', () => {
  for (const ok of ['/', '/health', '/api/v1/status?full=1&x=2', '/città', '/~user/a+b,c;d@e'])
    assert.ok(MONITOR_PATH.test(ok), ok);
  for (const bad of ['health', '/a b', '/<script>', '/"x"', "/it's", `/${'a'.repeat(199)}`])
    assert.ok(!MONITOR_PATH.test(bad), bad);
  assert.equal(normalizeMonitor({ method: 'http', path: '/<x>' }).path, undefined);
});

test('reloading after a conflict reads the board the same way as the first load', async () => {
  const store = new Store(normalize({ kind: 'network', name: 'Prima', nodes: [], edges: [] }));
  const api = { getBoard: async () => ({ rev: 7, name: 'Sede', kind: 'network', data: {} }) };
  const persistence = new Persistence(store, api, { boardId: 'abc' });
  await persistence.reloadFromServer();
  assert.equal(persistence.rev, 7);
  assert.equal(store.state.name, 'Sede'); // empty data: the name comes from the server record
  assert.equal(store.state.kind, 'network');
});

test('board picker: loading, empty list, error and choice', async () => {
  const picks = [];
  const make = (load) => boardPicker({ label: 'Scegli', load, empty: 'Nessuna', onPick: (b) => picks.push(b.id) });

  const empty = make(async () => []);
  empty.start.click();
  await settle();
  assert.equal(empty.picker.textContent, 'Nessuna');

  const failing = make(async () => {
    throw new Error('down');
  });
  failing.start.click();
  await settle();
  assert.match(failing.picker.textContent, /Impossibile/);

  const ok = make(async () => [
    { id: 'a', name: 'Sede', owner: 'anna' },
    { id: 'b', name: 'Filiale', owner: 'bruno' },
  ]);
  ok.start.click();
  assert.equal(ok.start.disabled, true);
  await settle();
  const select = ok.picker.querySelector('select');
  assert.deepEqual(
    [...select.options].map((o) => o.textContent),
    ['Scegli la lavagna…', 'Sede (anna)', 'Filiale (bruno)'],
  );
  select.value = 'b';
  select.dispatchEvent(new dom.window.Event('change'));
  assert.deepEqual(picks, ['b']);
});
