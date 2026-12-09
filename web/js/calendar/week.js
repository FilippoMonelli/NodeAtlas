// Week view: seven day columns on a 24-hour axis; overlapping runs sit side by side.

import { DAYS } from '../config.js';
import { h } from '../dom.js';
import { addDays, eventsOn, formatMinutes, sameDay, startOfWeek } from '../schedule.js';
import { pad2 } from '../util.js';
import { assignLanes } from './layout.js';

export function renderWeek(cursor, ctx) {
  const { store, hidden, selected, today, selectDay, openJob } = ctx;
  const monday = startOfWeek(cursor);
  const hh = 44; // px per hour, keep in sync with --hh in calendar.css

  const inner = h('div', { class: 'wk-in' }, h('div', { class: 'wk-h corner' }));
  const columns = [];

  for (let i = 0; i < 7; i += 1) {
    const date = addDays(monday, i);
    const classes = ['wk-h'];
    if (sameDay(date, today)) classes.push('today');
    if (sameDay(date, selected)) classes.push('sel');
    inner.append(
      h(
        'button',
        { type: 'button', class: classes.join(' '), onclick: () => selectDay(date) },
        DAYS[i],
        h('b', null, date.getDate()),
      ),
    );

    const col = h('div', { class: 'wk-col' });
    const events = assignLanes(eventsOn(store.nodes, date, hidden));
    for (const ev of events) {
      const end = Math.min(ev.start + ev.dur, 1440); // runs past midnight are cut here
      const top = (ev.start / 60) * hh;
      const height = Math.max(((end - ev.start) / 60) * hh - 1, 16);
      const width = 100 / ev.lanes;
      col.append(
        h(
          'button',
          {
            type: 'button',
            class: 'blk',
            title: `${ev.job.name} — ${ev.s.label || ''} ${formatMinutes(ev.start)}–${formatMinutes(ev.start + ev.dur)}`,
            style: `--c:var(--j${ev.job.ci});top:${top}px;height:${height}px;left:calc(${ev.lane * width}% + 1px);width:calc(${width}% - 2px)`,
            onclick: () => openJob(ev.job.id),
          },
          h('b', null, formatMinutes(ev.start)),
          ev.job.name,
        ),
      );
    }
    columns.push(col);
  }

  const times = h('div', { class: 'wk-times' });
  for (let hour = 1; hour < 24; hour += 1) {
    times.append(h('span', { style: `top:${hour * hh}px` }, `${pad2(hour)}:00`));
  }
  // The axis and the day columns form one grid row.
  inner.append(times, ...columns);
  return h('div', { class: 'wk' }, inner);
}
