// Inventory of a board as CSV (for Excel: ';' separator, UTF-8 with BOM, CRLF line ends).

import { TYPES } from './config.js';
import { nodeSize } from './geometry.js';
import { t, locale } from './i18n.js';

const BOM = '﻿';

/** One CSV cell. A leading = + - @ would be run as a formula by spreadsheets, so it gets a quote in front. */
export function csvCell(value) {
  let text = String(value ?? '');
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return /[";\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function toCsv(rows) {
  return BOM + rows.map((row) => row.map(csvCell).join(';')).join('\r\n') + '\r\n';
}

/** Name of the first zone whose area contains the centre of the node ('' when none). */
export function zoneOf(board, node) {
  const size = nodeSize(node);
  const cx = node.x + size.w / 2;
  const cy = node.y + size.h / 2;
  const zone = (board.zones || []).find((z) => cx >= z.x && cx <= z.x + z.w && cy >= z.y && cy <= z.y + z.h);
  return zone ? zone.name || t('Zona') : '';
}

const nameOf = (n) => n.name || TYPES[n.type].label;

/** Text such as "Switch core (p.4), NAS (p.1)": the nodes a node is linked to. */
function linkedTo(byId, edges, node) {
  const parts = [];
  for (const e of edges) {
    const mine = e.from === node.id ? e.fp : e.to === node.id ? e.tp : undefined;
    if (mine === undefined) continue;
    const other = byId.get(e.from === node.id ? e.to : e.from);
    if (!other) continue;
    const theirs = e.from === node.id ? e.tp : e.fp;
    const ports = [mine ? t('da p.{port}', { port: mine }) : '', theirs ? t('a p.{port}', { port: theirs }) : '']
      .filter(Boolean)
      .join(' ');
    parts.push(`${nameOf(other)}${ports ? ` (${ports})` : ''}`);
  }
  return parts.join(', ');
}

/** Rows of the node inventory: common columns, then one column per field label used on the board. */
export function inventoryRows(board) {
  const labels = [];
  for (const n of board.nodes) {
    for (const f of TYPES[n.type].fields) if (!labels.includes(f.label)) labels.push(f.label);
  }
  const byId = new Map(board.nodes.map((n) => [n.id, n])); // once, not once per row
  const rows = [
    [
      t('Tipo'),
      t('Nome'),
      t('Zona'),
      ...labels,
      t('Porte'),
      t('Collegato a'),
      t('Pianificazioni'),
      t('Altre specifiche'),
      t('Note'),
    ],
  ];
  const ordered = [...board.nodes].sort(
    (a, b) =>
      TYPES[a.type].label.localeCompare(TYPES[b.type].label, locale()) || nameOf(a).localeCompare(nameOf(b), locale()),
  );
  for (const n of ordered) {
    const spec = TYPES[n.type];
    const byLabel = new Map(spec.fields.map((f) => [f.label, (n.fields || {})[f.k] || '']));
    rows.push([
      spec.label,
      n.name,
      zoneOf(board, n),
      ...labels.map((l) => byLabel.get(l) || ''),
      n.ports || '',
      linkedTo(byId, board.edges, n),
      (n.schedules || [])
        .map((s) => `${s.label || t('Pianificazione')} ${s.time}`)
        .join('; ')
        .replace(/;/g, ','),
      (n.custom || [])
        .filter((c) => c.k || c.v)
        .map((c) => `${c.k}: ${c.v}`)
        .join(' | '),
      n.notes,
    ]);
  }
  return rows;
}

export function linkRows(board) {
  const byId = new Map(board.nodes.map((n) => [n.id, n]));
  const vlans = new Map((board.vlans || []).map((v) => [v.id, v]));
  const rows = [[t('Da'), t('Porta'), t('A'), t('Porta'), t('Etichetta'), 'VLAN', t('Note')]];
  for (const e of board.edges) {
    const a = byId.get(e.from);
    const b = byId.get(e.to);
    if (!a || !b) continue;
    const list = (e.vlans || []).map((id) => vlans.get(id)).filter(Boolean);
    rows.push([
      nameOf(a),
      e.fp || '',
      nameOf(b),
      e.tp || '',
      e.label,
      list.map((v) => `${v.id}${v.name ? ` ${v.name}` : ''}`).join(', '),
      e.note,
    ]);
  }
  return rows;
}
