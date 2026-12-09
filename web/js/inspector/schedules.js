// Editor for the schedules of a job node. These feed the calendar.

import { DAYS } from '../config.js';
import { h } from '../dom.js';
import { iconButton } from '../icons.js';
import { defaultSchedule } from '../model.js';
import { clamp, num } from '../util.js';
import { field, section, selectInput, textInput } from './widgets.js';
import { t } from '../i18n.js';

const FREQUENCIES = [
  ['daily', t('Ogni giorno')],
  ['weekly', t('Ogni settimana')],
  ['monthly', t('Ogni mese')],
];

function monthDayOptions() {
  const options = [];
  for (let d = 1; d <= 31; d += 1) options.push([String(d), t('Giorno {d}', { d })]);
  options.push(['L', t('Ultimo giorno del mese')]);
  return options;
}

export function scheduleSection(node, ctx) {
  const { store } = ctx;
  const nodeId = node.id;

  /** Change one schedule of this node. `key` merges rapid edits into one undo step. */
  function editSchedule(scheduleId, mutate, key) {
    store.editNode(
      nodeId,
      (n) => {
        const schedule = (n.schedules || []).find((s) => s.id === scheduleId);
        if (schedule) mutate(schedule);
      },
      key ? key + scheduleId : null,
    );
  }

  function dayToggles(schedule) {
    return h(
      'div',
      { class: 'days', role: 'group', 'aria-label': t('Giorni della settimana') },
      DAYS.map((name, index) =>
        h(
          'button',
          {
            type: 'button',
            class: 'day',
            'aria-pressed': String((schedule.days || []).includes(index)),
            onclick: (event) => {
              const button = event.currentTarget;
              editSchedule(
                schedule.id,
                (s) => {
                  const at = s.days.indexOf(index);
                  if (at >= 0) s.days.splice(at, 1);
                  else s.days.push(index);
                  button.setAttribute('aria-pressed', String(at < 0));
                },
                'days',
              );
            },
          },
          name.slice(0, 2),
        ),
      ),
    );
  }

  function row(schedule) {
    const id = schedule.id;
    const parts = [
      h(
        'div',
        { class: 'sched-top' },
        textInput(
          schedule.label,
          t('Etichetta (es. Full domenicale)'),
          (v) =>
            editSchedule(
              id,
              (s) => {
                s.label = v;
              },
              'label',
            ),
          { 'aria-label': t('Etichetta della pianificazione') },
        ),
        iconButton(
          'x',
          t('Rimuovi pianificazione'),
          () => {
            store.editNode(nodeId, (n) => {
              n.schedules = n.schedules.filter((s) => s.id !== id);
            });
            ctx.render();
          },
          'small',
        ),
      ),

      h(
        'div',
        { class: 'sched-mid' },
        selectInput(FREQUENCIES, schedule.freq, (v) => {
          editSchedule(id, (s) => {
            s.freq = v;
            if (v === 'weekly' && !(s.days && s.days.length)) s.days = [0, 1, 2, 3, 4];
          });
          ctx.render();
        }),
        h('input', {
          type: 'time',
          value: schedule.time,
          'aria-label': t('Ora di avvio'),
          oninput: (event) => {
            if (event.target.value)
              editSchedule(
                id,
                (s) => {
                  s.time = event.target.value;
                },
                'time',
              );
          },
        }),
        h(
          'label',
          { class: 'inline' },
          h('input', {
            type: 'number',
            min: '5',
            max: '1440',
            step: '5',
            value: String(schedule.dur),
            'aria-label': t('Durata in minuti'),
            oninput: (event) =>
              editSchedule(
                id,
                (s) => {
                  s.dur = clamp(Math.round(num(event.target.value, 60)), 5, 1440);
                },
                'dur',
              ),
          }),
          h('span', null, t('min')),
        ),
      ),
    ];

    if (schedule.freq === 'weekly') parts.push(dayToggles(schedule));
    if (schedule.freq === 'monthly') {
      parts.push(
        field(
          t('Giorno del mese'),
          selectInput(monthDayOptions(), String(schedule.monthDay), (v) => {
            editSchedule(
              id,
              (s) => {
                s.monthDay = v === 'L' ? 'L' : Number(v);
              },
              'monthday',
            );
          }),
        ),
      );
    }
    return h('div', { class: 'sched' }, parts);
  }

  const list = h('div', { class: 'lk-group' }, (node.schedules || []).map(row));
  return section(
    t('Pianificazione'),
    list,
    h(
      'button',
      {
        type: 'button',
        class: 'btn',
        onclick: () => {
          store.editNode(nodeId, (n) => {
            n.schedules.push(defaultSchedule());
          });
          ctx.render();
        },
      },
      t('Aggiungi pianificazione'),
    ),
  );
}
