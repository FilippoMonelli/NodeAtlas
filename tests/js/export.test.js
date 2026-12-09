import assert from 'node:assert/strict';
import { test } from 'node:test';
import { csvCell, inventoryRows, linkRows, toCsv, zoneOf } from '../../web/js/inventory.js';
import { normalize, sample, sampleFor } from '../../web/js/model.js';
import { buildPdf } from '../../web/js/pdf.js';

test('CSV cells: quoting, separators and formula injection', () => {
  assert.equal(csvCell('semplice'), 'semplice');
  assert.equal(csvCell('a;b'), '"a;b"');
  assert.equal(csvCell('dice "ciao"'), '"dice ""ciao"""');
  assert.equal(csvCell('riga1\nriga2'), '"riga1\nriga2"');
  assert.equal(csvCell('=SOMMA(A1:A2)'), "'=SOMMA(A1:A2)");
  assert.equal(csvCell('+39 0522 123456'), "'+39 0522 123456");
  assert.equal(csvCell(null), '');
  assert.equal(csvCell(12), '12');
});

test('inventory: header, one row per node, zone and links', () => {
  const board = normalize(sampleFor('network'));
  board.zones = [{ id: 'z1', name: 'CED', x: 0, y: 500, w: 700, h: 300 }];
  const rows = inventoryRows(board);
  assert.deepEqual(rows[0].slice(0, 3), ['Tipo', 'Nome', 'Zona']);
  assert.equal(rows.length, board.nodes.length + 1);
  const header = rows[0];
  const row = rows.find((r) => r[1] === 'Server gestionale');
  assert.equal(row[2], 'CED');
  assert.equal(row[header.indexOf('Indirizzo IP')], '192.168.1.10');
  assert.match(row[header.indexOf('Collegato a')], /Switch core/);
  assert.equal(
    zoneOf(
      board,
      board.nodes.find((n) => n.id === 'c3'),
    ),
    '',
  );
  const links = linkRows(board);
  assert.equal(links.length, board.edges.length + 1);
  assert.ok(links.some((r) => r[0] === 'Switch core' && r[2] === 'Server gestionale' && r[5].startsWith('10')));
});

test('CSV output: BOM, semicolons, CRLF; backup board has its own columns', () => {
  const csv = toCsv(inventoryRows(normalize(sample())));
  assert.equal(csv.charCodeAt(0), 0xfeff);
  assert.ok(csv.includes('\r\n'));
  assert.match(csv.split('\r\n')[0], /^\uFEFFTipo;Nome;Zona;Tecnologia o ruolo;/);
  assert.match(csv, /Cluster Proxmox/);
});

test('PDF: valid structure, offsets point at objects, accents stay one byte', () => {
  const jpeg = Uint8Array.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 0xff, 0xd9]);
  const pdf = buildPdf({ jpeg, width: 1200, height: 600, title: 'Rete (sede) è \\ prova', subtitle: 'Esportato' });
  const text = Buffer.from(pdf).toString('latin1');
  assert.ok(text.startsWith('%PDF-1.4'));
  assert.ok(text.trimEnd().endsWith('%%EOF'));
  assert.match(text, /\/MediaBox \[0 0 842 595\]/); // landscape for a wide board
  assert.match(text, /\(Rete \\\(sede\\\) \xE8 \\\\ prova\) Tj/);
  const xref = Number(/startxref\n(\d+)/.exec(text)[1]);
  assert.equal(text.slice(xref, xref + 4), 'xref');
  const entries = [...text.slice(xref).matchAll(/(\d{10}) 00000 n /g)].map((m) => Number(m[1]));
  assert.equal(entries.length, 6);
  entries.forEach((offset, i) => assert.equal(text.slice(offset, offset + `${i + 1} 0 obj`.length), `${i + 1} 0 obj`));
  const len = Number(
    /\/Length (\d+)>>/.exec(text)?.[1] ?? /\/Length (\d+) >>/.exec(text.slice(text.indexOf('/Subtype /Image')))[1],
  );
  assert.equal(len, jpeg.length);
  const dash = Buffer.from(buildPdf({ jpeg, width: 10, height: 10, title: 'Rete – esempio' })).toString('latin1');
  assert.match(dash, /\(Rete - esempio\) Tj/);
  const portrait = Buffer.from(buildPdf({ jpeg, width: 400, height: 800, title: 'x' })).toString('latin1');
  assert.match(portrait, /\/MediaBox \[0 0 595 842\]/);
});

test('cross-board reference is kept only when well formed', () => {
  const board = normalize({
    nodes: [
      { id: 'a', type: 'source', ref: { board: 'abc123', node: 'n9', name: 'Sede · Server' } },
      { id: 'b', type: 'source', ref: { board: '../../etc', node: 'x' } },
      { id: 'c', type: 'source', ref: { board: 'ok', node: '<script>' } },
    ],
  });
  assert.deepEqual(board.nodes[0].ref, { board: 'abc123', node: 'n9', name: 'Sede · Server' });
  assert.equal(board.nodes[1].ref, undefined);
  assert.deepEqual(board.nodes[2].ref, { board: 'ok', node: '', name: '' });
});

test('version diff: added, removed, edited, moved, links', async () => {
  const { diffBoards, describeDiff } = await import('../../web/js/versions.js');
  const now = normalize(sampleFor('network'));
  const past = JSON.parse(JSON.stringify(now));
  assert.equal(diffBoards(now, past).none, true);

  past.nodes = past.nodes.filter((n) => n.id !== 'c5'); // not there back then
  past.nodes.push({ id: 'old', type: 'client', name: 'PC vecchio', x: 0, y: 0, fields: {}, custom: [], notes: '' });
  past.nodes.find((n) => n.id === 'c1').fields.ip = '10.9.9.9'; // edited
  past.nodes.find((n) => n.id === 'c2').x += 48; // only moved
  past.edges = past.edges.slice(1);
  const diff = diffBoards(now, past);
  assert.deepEqual(diff.added, ['PC vecchio']);
  assert.deepEqual(diff.removed, ['Notebook ospiti']);
  assert.deepEqual(diff.changed, ['Server gestionale']);
  assert.deepEqual(diff.moved, ['NAS backup']);
  assert.equal(diff.edgesAdded, 0);
  assert.equal(diff.edgesRemoved, 1);
  assert.equal(diff.none, false);
  const text = describeDiff(diff).join(' ');
  assert.match(text, /Ricompare 1 nodo: PC vecchio/);
  assert.match(text, /Scompare 1 nodo: Notebook ospiti/);
});
