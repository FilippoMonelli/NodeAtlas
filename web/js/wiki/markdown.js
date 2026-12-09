// Markdown editing in a text box: wrapping the selection, prefixing lines, inserting blocks.
// Every change goes through setRangeText (so the browser's own undo keeps working) and fires "input".

export function markdownEditing(input) {
  const changed = () => {
    input.focus();
    input.dispatchEvent(new Event('input'));
  };

  return {
    /** Replaces the selection with before + (selection or placeholder) + after, and selects the inner text. */
    wrap(before, after = '', placeholder = '') {
      const { selectionStart: start, selectionEnd: end, value } = input;
      const inner = value.slice(start, end) || placeholder;
      input.setRangeText(before + inner + after, start, end, 'end');
      input.setSelectionRange(start + before.length, start + before.length + inner.length);
      changed();
    },

    /** Puts `prefix` (a string, or a function of the line's index) at the start of every selected line. */
    linePrefix(prefix) {
      const { selectionStart: start, selectionEnd: end, value } = input;
      const from = value.lastIndexOf('\n', start - 1) + 1;
      const lines = value.slice(from, end).split('\n');
      const text = lines.map((line, i) => (typeof prefix === 'function' ? prefix(i) : prefix) + line).join('\n');
      input.setRangeText(text, from, end, 'end');
      changed();
    },

    /** Inserts a block on its own lines at the cursor. */
    block(text) {
      const { selectionStart: start, selectionEnd: end, value } = input;
      // A blank line before the block, or Markdown may glue it to a list or a table above.
      const head = value.slice(0, start);
      const before = !head || head.endsWith('\n\n') ? '' : head.endsWith('\n') ? '\n' : '\n\n';
      const after = value[end] && value[end] !== '\n' ? '\n\n' : '\n';
      input.setRangeText(before + text + after, start, end, 'end');
      changed();
    },
  };
}
