// Translations: every t()/tn() text in the code has an English entry, placeholders match, nothing is empty,
// the Italian source is returned unchanged, and a page started in English really shows English.

import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import EN from '../../web/js/i18n/en.js';
import { getLanguage, setLanguage, t, tn } from '../../web/js/i18n.js';

const ROOT = new URL('../../web/js/', import.meta.url).pathname;

// Every area file present (the optional features have theirs only where their code is: see config/features.py).
const AREAS = {};
for (const name of readdirSync(join(ROOT, 'i18n')).sort()) {
  const m = /^en-([\w-]+)\.js$/.exec(name);
  if (m) AREAS[m[1]] = (await import(join(ROOT, 'i18n', name))).default;
}
const CORE_AREAS = ['app', 'board', 'core', 'inspector', 'inventory'];
const FEATURE_AREAS = Object.keys(AREAS).filter((name) => !CORE_AREAS.includes(name));
const ALL = Object.assign({}, ...Object.values(AREAS));

function sources(dir = ROOT) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (name === 'i18n') return [];
    if (name === 'i18n.js') return []; // its own comments show examples
    return statSync(path).isDirectory() ? sources(path) : path.endsWith('.js') ? [path] : [];
  });
}

const STRING = String.raw`(?:'((?:\\.|[^'\\])*)'|"((?:\\.|[^"\\])*)"|\x60((?:\\.|[^\x60\\$])*)\x60)`;
const unescape = (s) =>
  s.replace(/\\(['"\\n]|u[0-9a-fA-F]{4})/g, (m, c) =>
    c === 'n' ? '\n' : c[0] === 'u' ? String.fromCharCode(parseInt(c.slice(1), 16)) : c,
  );
const pick = (m, i) => unescape(m[i] ?? m[i + 1] ?? m[i + 2]);

const single = new RegExp(String.raw`(?<![\w.$])t\(\s*${STRING}`, 'g');
const plural = new RegExp(String.raw`(?<![\w.$])tn\(\s*${STRING}\s*,\s*${STRING}`, 'g');

/** Literal keys used in one source text: t('...') and tn('one', 'other', ...). */
function keysOf(text) {
  const keys = [];
  for (const m of text.matchAll(single)) keys.push(pick(m, 1));
  for (const m of text.matchAll(plural)) keys.push(pick(m, 1), pick(m, 4));
  return keys;
}

/** Literal keys used in the code, with the file that uses them. */
function usedKeys() {
  const keys = new Map();
  for (const file of sources())
    for (const key of keysOf(readFileSync(file, 'utf8'))) keys.set(key, file.replace(ROOT, ''));
  return keys;
}

const placeholders = (s) =>
  [...s.matchAll(/\{(\w+)\}/g)]
    .map((m) => m[1])
    .sort()
    .join(',');

test('every text wrapped in t()/tn() has an English entry', () => {
  const keys = usedKeys();
  assert.ok(keys.size > 250, `found only ${keys.size} texts: is the scanner broken?`);
  const missing = [...keys]
    .filter(([key]) => !Object.prototype.hasOwnProperty.call(ALL, key))
    .map(([key, file]) => `${file}: ${key}`);
  assert.deepEqual(missing, []);
});

test('a module finds its texts: in the core dictionary or in a feature file it imports itself', () => {
  const lost = [];
  for (const file of sources()) {
    const text = readFileSync(file, 'utf8');
    const imported = new Set([...text.matchAll(/^import '(?:\.\.?\/)+i18n\/en-([\w-]+)\.js';/gm)].map((m) => m[1]));
    for (const key of keysOf(text)) {
      if (Object.prototype.hasOwnProperty.call(EN, key)) continue;
      if (![...imported].some((area) => AREAS[area] && Object.prototype.hasOwnProperty.call(AREAS[area], key))) {
        lost.push(`${file.replace(ROOT, '')}: ${key}`);
      }
    }
  }
  assert.deepEqual(lost, []);
});

test('the core dictionary holds only the core areas', () => {
  assert.equal(Object.keys(EN).length, Object.keys(Object.assign({}, ...CORE_AREAS.map((name) => AREAS[name]))).length);
  for (const name of FEATURE_AREAS) {
    const own = Object.keys(AREAS[name]).filter((key) => !Object.prototype.hasOwnProperty.call(EN, key));
    assert.ok(own.length > 0, `${name}: nothing of its own`);
  }
});

test('English entries: not empty, same placeholders as the Italian key', () => {
  const bad = [];
  for (const [key, value] of Object.entries(ALL)) {
    if (typeof value !== 'string' || !value.trim()) bad.push(`empty: ${key}`);
    else if (placeholders(key) !== placeholders(value)) bad.push(`placeholders differ: ${key} -> ${value}`);
  }
  assert.deepEqual(bad, []);
});

test('the area dictionaries do not contradict each other', () => {
  const seen = new Map();
  const clashes = [];
  for (const [name, dict] of Object.entries(AREAS)) {
    for (const [key, value] of Object.entries(dict)) {
      if (seen.has(key) && seen.get(key).value !== value)
        clashes.push(`${key}: "${seen.get(key).value}" (${seen.get(key).name}) vs "${value}" (${name})`);
      else seen.set(key, { name, value });
    }
  }
  assert.deepEqual(clashes, []);
});

test('Italian is returned as written, with placeholders and plurals', () => {
  const before = getLanguage();
  setLanguage('it');
  assert.equal(t('Aggiungi nodo'), 'Aggiungi nodo');
  assert.equal(t('{n} nodi', { n: 3 }), '3 nodi');
  assert.equal(tn('{n} nodo', '{n} nodi', 1), '1 nodo');
  assert.equal(tn('{n} nodo', '{n} nodi', 2), '2 nodi');
  assert.equal(t('testo che non esiste'), 'testo che non esiste');
  setLanguage(before);
});

test('English: translation, placeholders, plurals, fallback to the Italian text', () => {
  const before = getLanguage();
  setLanguage('en');
  assert.equal(t('Sotto-progetto'), 'Sub-project');
  assert.equal(tn('{n} porta', '{n} porte', 1), '1 port');
  assert.equal(tn('{n} porta', '{n} porte', 4), '4 ports');
  assert.equal(t('testo che non esiste'), 'testo che non esiste');
  setLanguage(before);
});

/** Run a snippet as a page started in English (module-level texts are computed at load time). */
function inEnglish(code) {
  const script = `globalThis.NODEATLAS_LANG = 'en';\n${code}`;
  return execFileSync(process.execPath, ['--input-type=module', '-e', script], {
    cwd: new URL('../../', import.meta.url).pathname,
    encoding: 'utf8',
  });
}

test('a page started in English shows English: types, fields, checks, example boards', () => {
  const out = JSON.parse(
    inEnglish(`
    const { TYPES, KINDS } = await import('./web/js/config.js');
    const { sampleFor } = await import('./web/js/model.js');
    const { runChecks } = await import('./web/js/checks.js');
    const net = sampleFor('network');
    const bk = sampleFor('backup');
    console.log(JSON.stringify({
      sub: TYPES.subproject.label,
      kinds: Object.values(KINDS).map((k) => k.label),
      cableOptions: TYPES.client.fields.find((f) => f.k === 'ctype').options.map((o) => (Array.isArray(o) ? o : [o, o])),
      netName: net.name,
      names: [...net.nodes, ...bk.nodes].map((n) => n.name),
      problems: runChecks(bk).map((p) => p.text),
    }));`),
  );
  assert.match(out.sub, /sub-?project/i);
  assert.ok(
    out.kinds.every((k) => !/[àèéìòù]|schema di|backup dei/i.test(k)),
    out.kinds.join(' | '),
  );
  const printer = out.cableOptions.find(([value]) => value === 'Stampante');
  assert.equal(printer[1], 'Printer', 'the stored value stays Italian, the label is English');
  assert.match(out.netName, /example/i);
  const italianLooking = out.names.filter((n) => /\b(di|del|della|dei|sede|posta|produzione|esportazione)\b/i.test(n));
  assert.deepEqual(italianLooking, []);
});

test('the Italian page keeps the Italian words (module-level texts too)', () => {
  const out = JSON.parse(
    execFileSync(
      process.execPath,
      [
        '--input-type=module',
        '-e',
        `
    const { TYPES } = await import('./web/js/config.js');
    console.log(JSON.stringify({ sub: TYPES.subproject.label }));`,
      ],
      { cwd: new URL('../../', import.meta.url).pathname, encoding: 'utf8' },
    ),
  );
  assert.equal(out.sub, 'Sotto-progetto');
});
