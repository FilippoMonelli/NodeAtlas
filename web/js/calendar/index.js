// The calendar tab: month or week view of every job schedule on the board.

import { h } from '../dom.js';
import { iconButton } from '../icons.js';
import { t } from '../i18n.js';
import { addDays } from '../schedule.js';
import { renderMonth } from './month.js';
import { MONTHS, renderAgenda, renderLegend } from './side.js';
import { renderWeek } from './week.js';

const dayStart = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());

/**
 * `el` is the container, `openJob(id)` switches to the board with that job selected.
 * Returns { render }; call it when the tab becomes visible.
 */
export function createCalendar({ el, store, openJob }) {
  const today = dayStart(new Date());
  const state = { view: 'month', cursor: today, selected: today };
  const hidden = new Set(); // jobs hidden from the calendar (view-only, not saved)

  function shift(direction) {
    const { cursor } = state;
    state.cursor =
      state.view === 'month'
        ? new Date(cursor.getFullYear(), cursor.getMonth() + direction, 1)
        : addDays(cursor, 7 * direction);
    render();
  }

  function title() {
    if (state.view === 'month') return `${MONTHS[state.cursor.getMonth()]} ${state.cursor.getFullYear()}`;
    return t('Settimana del {day} {month} {year}', {
      day: state.cursor.getDate(),
      month: MONTHS[state.cursor.getMonth()],
      year: state.cursor.getFullYear(),
    });
  }

  function render() {
    const ctx = {
      store,
      hidden,
      today,
      openJob,
      selected: state.selected,
      rerender: render,
      selectDay: (date) => {
        state.selected = date;
        state.cursor = state.view === 'week' ? date : state.cursor;
        render();
      },
    };
    const viewButton = (view, label) =>
      h(
        'button',
        {
          type: 'button',
          'aria-pressed': String(state.view === view),
          onclick: () => {
            state.view = view;
            state.cursor = state.selected;
            render();
          },
        },
        label,
      );

    const bar = h(
      'div',
      { class: 'cal-bar' },
      h('h2', { class: 'cal-title', 'aria-live': 'polite' }, title()),
      h(
        'div',
        { class: 'cal-nav' },
        iconButton('chevL', t('Precedente'), () => shift(-1)),
        h(
          'button',
          {
            type: 'button',
            class: 'btn',
            onclick: () => {
              state.cursor = today;
              state.selected = today;
              render();
            },
          },
          t('Oggi'),
        ),
        iconButton('chevR', t('Successivo'), () => shift(1)),
      ),
      h(
        'div',
        { class: 'seg', role: 'group', 'aria-label': t('Vista') },
        viewButton('month', t('Mese')),
        viewButton('week', t('Settimana')),
      ),
    );

    const main = state.view === 'month' ? renderMonth(state.cursor, ctx) : renderWeek(state.cursor, ctx);
    const body = h(
      'div',
      { class: 'cal-body' },
      main,
      h('aside', { class: 'cal-side' }, renderAgenda(ctx), renderLegend(ctx)),
    );

    const scrollTop = el.scrollTop;
    el.replaceChildren(h('div', { class: 'cal' }, bar, body));
    el.scrollTop = scrollTop;

    if (state.view === 'week') {
      const wk = el.querySelector('.wk');
      if (wk && !wk.dataset.scrolled) {
        wk.scrollTop = 7 * 44;
        wk.dataset.scrolled = '1';
      }
    }
  }

  const refresh = () => {
    if (!el.hidden) render();
  };
  store.on('commit', refresh);
  store.on('restore', refresh);
  render();
  return { render };
}
