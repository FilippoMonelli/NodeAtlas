// Right-hand column of the calendar: runs of the selected day and the job legend.

import { h } from '../dom.js';
import { t } from '../i18n.js';
import { describeSchedule, eventsOn, formatMinutes } from '../schedule.js';

const WEEKDAYS = [t('domenica'), t('lunedì'), t('martedì'), t('mercoledì'), t('giovedì'), t('venerdì'), t('sabato')];
const MONTHS = [
  t('gennaio'),
  t('febbraio'),
  t('marzo'),
  t('aprile'),
  t('maggio'),
  t('giugno'),
  t('luglio'),
  t('agosto'),
  t('settembre'),
  t('ottobre'),
  t('novembre'),
  t('dicembre'),
];

export function formatDate(date) {
  return `${WEEKDAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]}`;
}
export { MONTHS };

export function renderAgenda(ctx) {
  const { store, hidden, selected, openJob } = ctx;
  const events = eventsOn(store.nodes, selected, hidden);
  const box = h('section', { class: 'agenda' }, h('h3', null, formatDate(selected)));
  if (!events.length) box.append(h('p', { class: 'hint' }, t('Nessun job pianificato in questo giorno.')));

  for (const ev of events) {
    const destinations = store
      .neighbors(ev.job.id, 'out')
      .map((n) => n.name)
      .join(', ');
    const sources = store
      .neighbors(ev.job.id, 'in')
      .map((n) => n.name)
      .join(', ');
    box.append(
      h(
        'button',
        {
          type: 'button',
          class: 'ag-item link-row',
          style: `--c:var(--j${ev.job.ci})`,
          onclick: () => openJob(ev.job.id),
        },
        h('span', { class: 'ag-time' }, h('i'), `${formatMinutes(ev.start)}–${formatMinutes(ev.start + ev.dur)}`),
        h(
          'span',
          { class: 'ag-main' },
          h('strong', null, ev.job.name),
          ev.s.label ? h('span', null, ev.s.label) : null,
          sources || destinations ? h('span', { class: 'flow' }, `${sources || '?'} → ${destinations || '?'}`) : null,
        ),
      ),
    );
  }
  return box;
}

export function renderLegend(ctx) {
  const { store, hidden, rerender } = ctx;
  const jobs = store.nodes.filter((n) => n.type === 'job');
  const box = h('section', { class: 'legend' }, h('h3', null, t('Job')));
  if (!jobs.length) box.append(h('p', { class: 'hint' }, t('Aggiungi dei job alla lavagna per vederli qui.')));

  for (const job of jobs) {
    box.append(
      h(
        'label',
        { class: 'lg', style: `--c:var(--j${job.ci})` },
        h('input', {
          type: 'checkbox',
          checked: !hidden.has(job.id),
          onchange: (event) => {
            if (event.target.checked) hidden.delete(job.id);
            else hidden.add(job.id);
            rerender();
          },
        }),
        h('i'),
        h('span', { title: (job.schedules || []).map(describeSchedule).join('\n') }, job.name),
      ),
    );
  }
  return box;
}
