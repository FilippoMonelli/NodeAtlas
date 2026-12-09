// Month grid: one cell per day with up to three chips, the rest hidden behind "+N".

import { DAYS } from '../config.js';
import { h } from '../dom.js';
import { t } from '../i18n.js';
import { addDays, eventsOn, formatMinutes, sameDay, startOfWeek } from '../schedule.js';

export function renderMonth(cursor, ctx) {
  const { store, hidden, selected, today, selectDay } = ctx;
  const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
  const start = startOfWeek(first);
  const grid = h(
    'div',
    { class: 'mgrid', role: 'grid' },
    DAYS.map((d) => h('div', { class: 'dow', role: 'columnheader' }, d)),
  );

  for (let i = 0; i < 42; i += 1) {
    const date = addDays(start, i);
    const events = eventsOn(store.nodes, date, hidden);
    const classes = ['cell'];
    if (date.getMonth() !== cursor.getMonth()) classes.push('out');
    if (sameDay(date, today)) classes.push('today');
    if (sameDay(date, selected)) classes.push('sel');

    const chips = events
      .slice(0, 3)
      .map((ev) =>
        h(
          'div',
          { class: 'chip', style: `--c:var(--j${ev.job.ci})` },
          h('i'),
          h('span', { class: 'tm' }, formatMinutes(ev.start)),
          h('span', { class: 'nm' }, ev.job.name),
        ),
      );
    if (events.length > 3) chips.push(h('div', { class: 'more' }, `+${events.length - 3}`));

    grid.append(
      h(
        'button',
        {
          type: 'button',
          class: classes.join(' '),
          'aria-label': t('{date}: {count} esecuzioni', {
            date: `${date.getDate()}/${date.getMonth() + 1}`,
            count: events.length,
          }),
          onclick: () => selectDay(date),
        },
        h('span', { class: 'dn' }, date.getDate()),
        h('div', { class: 'chips' }, chips),
      ),
    );
  }
  return grid;
}
