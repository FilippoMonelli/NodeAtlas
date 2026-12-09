import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { JSDOM } from 'jsdom';

const helpers = readFileSync(new URL('../../web/js/page.js', import.meta.url), 'utf8');
const script = readFileSync(new URL('../../web/js/board-list.js', import.meta.url), 'utf8');

function page() {
  const card = (id, kind) =>
    `<li class="card" data-kind="${kind}"><label class="card-pick"><input type="checkbox" name="id" value="${id}" form="exportForm"></label><a class="card-main">${id}</a></li>`;
  const dom = new JSDOM(
    `<!doctype html><body>
    <form class="seg" data-list-filter action="/profilo/elenco/">
      <button type="submit" name="backup" value="0" data-kind="backup" aria-pressed="true">B</button>
      <button type="submit" name="network" value="0" data-kind="network" aria-pressed="true">N</button>
    </form>
    <form id="exportForm" action="/esporta/"><label class="pick-all" hidden><input type="checkbox" data-pick-all></label>
      <button type="submit" data-export>Esporta <span data-picked></span></button></form>
    <ul id="boards" data-view="list">${card('a', 'backup')}${card('b', 'network')}${card('c', 'network')}</ul>
  </body>`,
    { runScripts: 'outside-only', url: 'http://localhost/' },
  );
  dom.window.fetch = async () => ({ ok: true });
  dom.window.eval(helpers);
  dom.window.eval(script);
  const $ = (s) => dom.window.document.querySelector(s);
  const box = (id) => $(`input[value="${id}"]`);
  const change = (el) => el.dispatchEvent(new dom.window.Event('change', { bubbles: true }));
  return { dom, $, box, change };
}

test('board list: selection count, select all, export button', () => {
  const { $, box, change } = page();
  const all = $('[data-pick-all]');
  assert.equal($('.pick-all').hidden, false);
  assert.equal($('[data-export]').disabled, true);
  box('b').checked = true;
  change(box('b'));
  assert.equal($('[data-picked]').textContent, '1');
  assert.equal(all.indeterminate, true);
  all.checked = true;
  change(all);
  assert.deepEqual(
    ['a', 'b', 'c'].map((id) => box(id).checked),
    [true, true, true],
  );
  assert.equal($('[data-picked]').textContent, '3');
  assert.equal($('[data-export]').disabled, false);
});

test('board list: hiding a type unticks its boards; select all only takes visible ones', async () => {
  const { dom, $, box, change } = page();
  for (const id of ['a', 'b']) {
    box(id).checked = true;
    change(box(id));
  }
  const network = $('button[data-kind="network"]');
  const form = $('[data-list-filter]');
  form.dispatchEvent(Object.assign(new dom.window.Event('submit', { cancelable: true }), { submitter: network }));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(box('b').closest('li').hidden, true);
  assert.equal(box('b').checked, false);
  assert.equal($('[data-picked]').textContent, '1');
  const all = $('[data-pick-all]');
  assert.equal(all.checked, true); // the only visible board is ticked
  all.checked = false;
  change(all);
  all.checked = true;
  change(all);
  assert.deepEqual(
    ['a', 'b', 'c'].map((id) => box(id).checked),
    [true, false, false],
  );
});
