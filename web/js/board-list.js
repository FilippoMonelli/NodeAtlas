// Board list: switch between list and grid, turn the two board types on and off.
// Both choices are saved in the user's profile. Cards can be ticked and exported together. Without JavaScript the buttons post normal forms
// (the page reloads and the server renders the saved state); with it nothing reloads.
(function () {
  const list = document.getElementById('boards');
  if (!list || !window.fetch) return;
  /** @type {HTMLFormElement | null} */
  const viewForm = document.querySelector('[data-list-view]');
  /** @type {HTMLFormElement | null} */
  const filterForm = document.querySelector('[data-list-filter]');
  /** @type {NodeListOf<HTMLElement>} */
  const messages = document.querySelectorAll('.list-empty');
  const { post: save, autoClose } = window.nodeatlasPage;

  function refresh() {
    const on = new Set();
    for (const button of filterForm.querySelectorAll('button[data-kind]')) {
      if (!(button instanceof HTMLElement)) continue;
      if (button.getAttribute('aria-pressed') === 'true') on.add(button.dataset.kind);
    }
    let visible = 0;
    /** @type {NodeListOf<HTMLLIElement>} */
    const cards = list.querySelectorAll(':scope > li');
    for (const card of cards) {
      const show = on.has(card.dataset.kind);
      card.hidden = !show;
      if (show) visible += 1;
    }
    const state = !cards.length ? 'none' : !on.size ? 'off' : !visible ? 'filtered' : '';
    for (const message of messages) message.hidden = message.dataset.empty !== state;
    updatePicked();
  }

  // ---- selection and export -------------------------------------------------------
  const exportForm = document.getElementById('exportForm');
  /** @type {HTMLInputElement | null} */
  const pickAll = exportForm?.querySelector('[data-pick-all]');
  const picked = exportForm?.querySelector('[data-picked]');
  /** @type {HTMLButtonElement | null} */
  const exportButton = exportForm?.querySelector('[data-export]');
  /** @returns {HTMLInputElement[]} */
  const boxes = () => [...list.querySelectorAll('.card-pick input')].filter((box) => box instanceof HTMLInputElement);
  const hiddenCard = (/** @type {Element} */ box) => box.closest('li').hidden;

  function updatePicked() {
    if (!exportForm) return;
    // A card hidden by the filters is never exported by mistake.
    for (const box of boxes()) if (hiddenCard(box)) box.checked = false;
    const shown = boxes().filter((box) => !hiddenCard(box));
    const count = shown.filter((box) => box.checked).length;
    picked.textContent = count ? String(count) : '';
    exportButton.disabled = !count;
    pickAll.checked = count > 0 && count === shown.length;
    pickAll.indeterminate = count > 0 && count < shown.length;
    pickAll.disabled = !shown.length;
  }

  if (exportForm) {
    pickAll.closest('label').hidden = false;
    pickAll.addEventListener('change', () => {
      for (const box of boxes()) if (!hiddenCard(box)) box.checked = pickAll.checked;
      updatePicked();
    });
    list.addEventListener('change', (event) => {
      if (event.target instanceof Element && event.target.closest('.card-pick')) updatePicked();
    });
    updatePicked();
  }

  viewForm?.addEventListener('submit', async (event) => {
    const button = /** @type {HTMLButtonElement | null} */ (event.submitter);
    if (!button) return;
    event.preventDefault();
    const previous = list.dataset.view;
    const apply = (value) => {
      list.dataset.view = value;
      for (const other of viewForm.querySelectorAll('button'))
        other.setAttribute('aria-pressed', String(other.value === value));
    };
    apply(button.value);
    try {
      await save(viewForm, { view: button.value });
    } catch {
      apply(previous);
    }
  });

  filterForm?.addEventListener('submit', async (event) => {
    const button = /** @type {HTMLButtonElement | null} */ (event.submitter);
    if (!button) return;
    event.preventDefault();
    const turnOn = button.value === '1';
    const apply = (on) => {
      button.setAttribute('aria-pressed', String(on));
      button.value = on ? '0' : '1';
      refresh();
    };
    apply(turnOn);
    try {
      await save(filterForm, { [button.name]: turnOn ? '1' : '0' });
    } catch {
      apply(!turnOn);
    }
  });

  // The "import" and "new board" panels: one open at a time, closed with Escape or a click outside.
  const panels = ['importPanel', 'newBoard']
    .map((id) => document.getElementById(id))
    .filter((panel) => panel instanceof HTMLDetailsElement);
  for (const panel of panels) {
    autoClose(panel);
    panel.addEventListener('toggle', () => {
      if (!panel.open) return;
      for (const other of panels) if (other !== panel) other.open = false;
      /** @type {HTMLInputElement | null} */
      const field = panel.querySelector('input[type=text], input[type=file]');
      field?.focus();
    });
  }
})();
