// Job schedules: when does a job run on a given day? Pure functions, no DOM.
//
// A schedule is { id, label, freq: 'daily'|'weekly'|'monthly', time: 'HH:MM',
// days: [0..6] (0 = Monday), monthDay: 1..31 | 'L' (last day), dur: minutes }.

import { DAYS } from './config.js';
import { pad2 } from './util.js';
import { t } from './i18n.js';

export function toMinutes(time) {
  const [h, m] = String(time || '00:00').split(':');
  return (Number(h) || 0) * 60 + (Number(m) || 0);
}

/** Minutes since midnight to "HH:MM", wrapping past midnight. */
export function formatMinutes(total) {
  const t = ((total % 1440) + 1440) % 1440;
  return `${pad2(Math.floor(t / 60))}:${pad2(t % 60)}`;
}

export function describeSchedule(s) {
  if (s.freq === 'daily') return t('Ogni giorno {time}', { time: s.time });
  if (s.freq === 'weekly') {
    const days = [...(s.days || [])].sort((a, b) => a - b);
    if (days.length === 7) return t('Ogni giorno {time}', { time: s.time });
    return t('{days} {time}', {
      days: days.length ? days.map((i) => DAYS[i]).join(' ') : t('Nessun giorno'),
      time: s.time,
    });
  }
  return s.monthDay === 'L'
    ? t('Ultimo giorno del mese {time}', { time: s.time })
    : t('Il {day} del mese {time}', { day: s.monthDay, time: s.time });
}

/** Does schedule `s` start on calendar day `date` (a local Date)? */
export function occursOn(s, date) {
  if (s.freq === 'daily') return true;
  if (s.freq === 'weekly') return (s.days || []).includes((date.getDay() + 6) % 7);
  const lastDay = new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
  const wanted = s.monthDay === 'L' ? lastDay : Math.min(Number(s.monthDay) || 1, lastDay);
  return date.getDate() === wanted;
}

/**
 * Every job run that starts on `date`, sorted by start time.
 * `hidden` is a Set of job ids to leave out.
 */
export function eventsOn(nodes, date, hidden = new Set()) {
  const events = [];
  for (const job of nodes) {
    if (job.type !== 'job' || hidden.has(job.id)) continue;
    for (const s of job.schedules || []) {
      if (occursOn(s, date)) {
        events.push({ job, s, start: toMinutes(s.time), dur: Math.max(5, Number(s.dur) || 30) });
      }
    }
  }
  return events.sort((a, b) => a.start - b.start || a.dur - b.dur);
}

export function sameDay(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

/** Monday of the week containing `date`. */
export function startOfWeek(date) {
  const d = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d;
}

export function addDays(date, n) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + n);
}
