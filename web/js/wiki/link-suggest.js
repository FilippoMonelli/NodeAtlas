// Suggestions for [[board:ID]] and [[board:ID#NODE]] in the documentation editor.
// Typing "[[board:" lists the boards the user can open; after "#" the nodes of that board.
// Choosing one writes the id: nobody has to copy it from the address bar.

import { h } from '../dom.js';

// what is being written: the board id after "[[board:", then the node after "#"
const CONTEXT = /\[\[board:([^[\]\n|#]*)(?:#([^[\]\n|]*))?$/;
const MAX = 50;

// what the hidden copy of the text box takes from it, to find where the cursor is on screen
const MIRRORED = [
  'boxSizing',
  'width',
  'borderTopWidth',
  'borderRightWidth',
  'borderBottomWidth',
  'borderLeftWidth',
  'paddingTop',
  'paddingRight',
  'paddingBottom',
  'paddingLeft',
  'fontFamily',
  'fontSize',
  'fontWeight',
  'fontStyle',
  'lineHeight',
  'letterSpacing',
  'wordSpacing',
  'tabSize',
  'textIndent',
  'textTransform',
];

/** Matches first where a text starts with the query, then where it contains it. */
export function rank(items, query, texts) {
  const q = query.trim().toLocaleLowerCase();
  if (!q) return items.slice(0, MAX);
  const scored = [];
  for (const item of items) {
    const values = texts(item).map((v) => (v || '').toLocaleLowerCase());
    const score = values.some((v) => v.startsWith(q)) ? 0 : values.some((v) => v.includes(q)) ? 1 : -1;
    if (score >= 0) scored.push([score, item]);
  }
  return scored
    .sort((a, b) => a[0] - b[0])
    .map((x) => x[1])
    .slice(0, MAX);
}

/** The boards and nodes the suggestions offer, each asked to the server once. */
function catalogue(boardsUrl, nodesUrl) {
  let boards = null;
  const nodes = new Map();
  const getJson = async (url) => {
    const response = await fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } });
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  };
  return {
    boards() {
      if (!boards)
        boards = getJson(boardsUrl)
          .then((a) => a.boards)
          .catch((error) => {
            boards = null;
            throw error;
          });
      return boards;
    },
    nodes(boardId) {
      if (!nodes.has(boardId)) {
        nodes.set(
          boardId,
          getJson(nodesUrl.replace('BOARD', encodeURIComponent(boardId)))
            .then((a) => a.nodes)
            .catch((error) => {
              if (error.message !== '404') nodes.delete(boardId);
              return error.message === '404' ? [] : Promise.reject(error);
            }),
        );
      }
      return nodes.get(boardId);
    },
  };
}

/** Where the cursor of `input` is on screen: a hidden copy of the text box, with a marker at the cursor. */
function caretPoint(input) {
  const style = window.getComputedStyle(input);
  const mirror = h('div');
  for (const prop of MIRRORED) mirror.style[prop] = style[prop];
  Object.assign(mirror.style, {
    position: 'absolute',
    visibility: 'hidden',
    top: '0',
    left: '0',
    whiteSpace: 'pre-wrap',
    overflowWrap: 'break-word',
    overflow: 'hidden',
  });
  const marker = h('span', null, '​');
  mirror.append(input.value.slice(0, input.selectionEnd), marker);
  document.body.append(mirror);
  const point = {
    top: marker.offsetTop - input.scrollTop,
    left: marker.offsetLeft - input.scrollLeft,
    height: marker.offsetHeight,
  };
  mirror.remove();
  return point;
}

/**
 * Attaches the suggestions to the editor's text box. `msg(key, params)` gives the page's translated texts.
 * Returns { update() }, to look again at what is being typed (e.g. after a toolbar button wrote "[[board:").
 */
export function createLinkSuggest({ form, input, msg }) {
  const { boardsUrl, nodesUrl } = form.dataset;
  if (!boardsUrl || !nodesUrl) return { update() {} };
  const data = catalogue(boardsUrl, nodesUrl);

  const head = h('div', { class: 'suggest-head' });
  const list = h('ul', { id: 'linkSuggestList', role: 'listbox' });
  const box = h('div', { class: 'link-suggest' }, head, list, h('div', { class: 'suggest-foot' }, msg('SuggestHint')));
  box.hidden = true;
  document.body.append(box);
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-controls', list.id);
  input.setAttribute('aria-expanded', 'false');

  let items = [];
  let active = 0;
  let context = null; // { from, to, mode: 'board' | 'node', boardId }
  let ticket = 0;

  function close() {
    box.hidden = true;
    context = null;
    items = [];
    input.removeAttribute('aria-activedescendant');
    input.setAttribute('aria-expanded', 'false');
  }

  function highlight(index) {
    active = index;
    [...list.children].forEach((li, i) => li.setAttribute('aria-selected', String(i === index)));
    const current = list.children[index];
    if (current && current.id) {
      input.setAttribute('aria-activedescendant', current.id);
      current.scrollIntoView({ block: 'nearest' });
    }
  }

  function show(title, entries, emptyText) {
    items = entries;
    head.textContent = title;
    list.replaceChildren(
      ...entries.map((entry, i) =>
        h(
          'li',
          {
            id: `linkSuggest${i}`,
            role: 'option',
            // mousedown, not click: the text box keeps the focus (and the cursor)
            onmousedown: (event) => {
              event.preventDefault();
              choose(i);
            },
            onmousemove: () => {
              if (active !== i) highlight(i);
            },
          },
          h('span', { class: 'suggest-label' }, entry.label),
          h('small', null, entry.meta),
        ),
      ),
    );
    if (!entries.length) list.append(h('li', { class: 'suggest-empty' }, emptyText));
    box.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    highlight(0);
    place();
  }

  function place() {
    if (box.hidden) return;
    const rect = input.getBoundingClientRect();
    const caret = caretPoint(input);
    const width = Math.min(380, window.innerWidth - 32);
    const left = Math.max(16, Math.min(rect.left + caret.left, window.innerWidth - width - 16));
    let top = rect.top + caret.top + caret.height + 4;
    const height = box.offsetHeight;
    if (top + height > window.innerHeight - 8) top = Math.max(8, rect.top + caret.top - height - 4);
    Object.assign(box.style, { left: `${left}px`, top: `${top}px`, width: `${width}px` });
  }

  async function update() {
    const caret = input.selectionEnd;
    if (input.selectionStart !== caret) {
      close();
      return;
    }
    const lineStart = input.value.lastIndexOf('\n', caret - 1) + 1;
    const match = CONTEXT.exec(input.value.slice(lineStart, caret));
    if (!match) {
      close();
      return;
    }
    const mine = ++ticket;
    const at = lineStart + match.index + '[[board:'.length;
    try {
      if (match[2] === undefined) {
        context = { mode: 'board', from: at, to: caret };
        if (box.hidden) show(msg('SuggestBoards'), [], msg('Loading'));
        const all = await data.boards();
        if (mine !== ticket) return;
        const found = rank(all, match[1], (b) => [b.name, b.id]);
        show(
          msg('SuggestBoards'),
          found.map((b) => ({ value: b.id, label: b.name, meta: b.id })),
          msg('NoBoards'),
        );
      } else {
        const boardId = match[1].trim();
        context = { mode: 'node', from: at + match[1].length + 1, to: caret, boardId };
        const all = await data.boards().catch(() => []);
        const board = all.find((b) => b.id === boardId);
        const title = msg('SuggestNodes', { board: board ? board.name : boardId });
        if (box.hidden) show(title, [], msg('Loading'));
        const found = rank(await data.nodes(boardId), match[2], (n) => [n.name, n.id, n.type, n.ip]);
        if (mine !== ticket) return;
        show(
          title,
          found.map((n) => ({
            value: n.id,
            label: n.name || msg('Unnamed'),
            meta: [n.id, n.type, n.ip].filter(Boolean).join(' · '),
          })),
          msg('NoNodes'),
        );
      }
    } catch {
      if (mine === ticket) show(head.textContent || msg('SuggestBoards'), [], msg('SuggestError'));
    }
  }

  /** Writes the chosen id in place of what was typed, and closes the link if it was still open. */
  function choose(index) {
    const entry = items[index];
    if (!entry || !context) return;
    const { value } = input;
    // the rest of an id already there after the cursor is replaced too
    const tail = /^[\w-]*/.exec(value.slice(context.to))[0].length;
    const end = context.to + tail;
    const after = value.slice(end);
    const closed =
      after.startsWith(']]') || after.startsWith('|') || (context.mode === 'board' && after.startsWith('#'));
    input.setRangeText(entry.value + (closed ? '' : ']]'), context.from, end, 'end');
    // a board: the cursor stays before "]]", ready for "#" and a node; a node: after the link
    const skip = context.mode === 'node' && (!closed || after.startsWith(']]')) ? 2 : 0;
    const cursor = context.from + entry.value.length + skip;
    input.setSelectionRange(cursor, cursor);
    close();
    input.focus();
    input.dispatchEvent(new Event('input'));
  }

  input.addEventListener('keydown', (event) => {
    if (box.hidden) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!items.length) return;
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      highlight((active + step + items.length) % items.length);
    } else if ((event.key === 'Enter' || event.key === 'Tab') && items.length && !event.shiftKey) {
      event.preventDefault();
      choose(active);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      close();
    }
  });
  input.addEventListener('input', () => update());
  input.addEventListener('click', () => update());
  input.addEventListener('keyup', (event) => {
    if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) update();
  });
  input.addEventListener('blur', () => close());
  input.addEventListener('scroll', place);
  window.addEventListener('resize', place);
  window.addEventListener('scroll', place, true);
  return { update };
}
