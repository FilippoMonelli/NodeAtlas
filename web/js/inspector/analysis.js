// Read-only panels computed from the board: protection of a source, space of a repository.

import { evaluate321, evaluateRpo, evaluateSpace } from '../analysis.js';
import { h } from '../dom.js';
import { formatDuration, formatGb } from '../units.js';
import { section } from './widgets.js';
import { t } from '../i18n.js';

const mark = (ok, unknown = false) =>
  h(
    'span',
    { class: unknown ? 'chk unk' : ok ? 'chk ok' : 'chk bad', 'aria-hidden': 'true' },
    unknown ? '?' : ok ? '✓' : '✗',
  );

function row(ok, label, detail, unknown = false) {
  return h(
    'div',
    { class: 'chk-row' },
    mark(ok, unknown),
    h('span', null, label),
    h('span', { class: 'muted' }, detail),
  );
}

/** 3-2-1 rule and declared RPO of a source. */
export function protectionSection(node, ctx) {
  const board = ctx.store.state;
  const rule = evaluate321(board, node.id);
  if (!rule.destinations.length) {
    return section(
      t('Protezione'),
      h(
        'p',
        { class: 'hint' },
        t(
          'Nessuna destinazione raggiungibile: collega la sorgente a un job e a un repository per vedere la regola 3-2-1.',
        ),
      ),
    );
  }
  const rows = [
    row(
      rule.enoughCopies,
      t('3 copie'),
      t('{copies} (originale + {n})', { copies: rule.copies, n: rule.destinations.length }),
    ),
    row(
      rule.enoughMedia,
      t('2 supporti'),
      rule.unknownMedia ? t('supporto non indicato su una destinazione') : t('{n} tipo/i', { n: rule.media }),
      rule.unknownMedia && !rule.enoughMedia,
    ),
    row(rule.offsite, t('1 copia fuori sede'), rule.offsite ? t('presente') : t('assente')),
  ];
  const rpo = evaluateRpo(board, node.id);
  if (rpo) {
    rows.push(
      row(
        rpo.ok,
        t('RPO {text}', { text: rpo.declaredText }),
        t('intervallo massimo tra i backup: {gap}', { gap: formatDuration(rpo.gap) }),
      ),
    );
  } else {
    rows.push(
      h(
        'p',
        { class: 'hint' },
        t('Aggiungi il campo «RPO» (es. 24 h) per confrontarlo con le pianificazioni dei job.'),
      ),
    );
  }
  return section(t('Protezione'), ...rows);
}

/** Used space of a repository or offsite copy. */
export function spaceSection(node, ctx) {
  const space = evaluateSpace(ctx.store.state, node.id);
  if (!space) return null;
  if (!space.sources.length) {
    return section(t('Spazio'), h('p', { class: 'hint' }, t('Nessuna sorgente arriva a questa destinazione.')));
  }
  const parts = [];
  if (space.capacityGb) {
    const pct = Math.min(100, Math.round(space.ratio * 100));
    parts.push(
      h(
        'div',
        { class: 'meter', role: 'img', 'aria-label': t('{pct}% della capacità', { pct }) },
        h('div', {
          class: `meter-fill${space.ratio > 1 ? ' bad' : space.ratio > 0.7 ? ' warn' : ''}`,
          style: `width:${pct}%`,
        }),
      ),
      h(
        'p',
        { class: 'hint' },
        t('{data} di dati collegati su {capacity} ({pct}%).', {
          data: formatGb(space.dataGb),
          capacity: formatGb(space.capacityGb),
          pct: Math.round(space.ratio * 100),
        }),
      ),
    );
  } else {
    parts.push(
      h(
        'p',
        { class: 'hint' },
        t('{data} di dati collegati. Indica la capacità (es. 24 TB) per vedere quanto spazio resta.', {
          data: formatGb(space.dataGb),
        }),
      ),
    );
  }
  if (space.unknown.length) {
    parts.push(
      h(
        'p',
        { class: 'hint' },
        t('Dimensione non indicata per: {names}.', { names: space.unknown.map((s) => s.name).join(', ') }),
      ),
    );
  }
  parts.push(
    h(
      'p',
      { class: 'hint muted' },
      t('La stima conta una copia completa dei dati: non tiene conto di retention e variazioni.'),
    ),
  );
  return section(t('Spazio'), ...parts);
}
