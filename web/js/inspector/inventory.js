// "Inventario" section of a network node: what the inventory knows about it beyond the drawing (who is in charge,
// tags, whether the office screen shows it, the VMs, containers and services it hosts). Read and written through
// the inventory API; the drawing fields (name, IP, site, notes) stay in the sections above.

import { h } from '../dom.js';
import { t } from '../i18n.js';
import { HOSTED_KINDS, KIND_LABELS, ORIGIN_LABELS, stateText } from '../inventory-labels.js';
import { field, section, selectInput, textInput } from './widgets.js';

const NETWORK_DEVICES = new Set([
  'client',
  'switch',
  'firewall',
  'ap',
  'radiolink',
  'internet',
  'router',
  'server',
  'patchpanel',
  'phone',
  'vm',
  'container',
  'service',
]);
const DEBOUNCE_MS = 700;

export function inventoryApplies(node, store) {
  return store.state.kind === 'network' && NETWORK_DEVICES.has(node.type) && !node.mirror && !!store.inventory;
}

export function inventorySection(node, ctx) {
  const { store } = ctx;
  const body = h('div', { class: 'inv-body' }, h('p', { class: 'hint' }, t("Caricamento dell'inventario…")));
  const sec = section(t('Inventario'), body);
  load(node, store, body, 0);
  return sec;
}

async function load(node, store, body, attempt) {
  let found = null;
  try {
    const answer = await store.inventory.api.assets({ board: store.boardId, node: node.id });
    found = answer.assets[0] || null;
  } catch {
    if (body.isConnected) body.replaceChildren(h('p', { class: 'hint' }, t('Inventario non raggiungibile.')));
    return;
  }
  if (!body.isConnected) return;
  if (!found) {
    // a node just added: the inventory follows the board at the next save (a few seconds)
    body.replaceChildren(h('p', { class: 'hint' }, t("Il nodo entra nell'inventario al prossimo salvataggio.")));
    if (attempt < 3) setTimeout(() => load(node, store, body, attempt + 1), 4000);
    return;
  }
  const detail = await store.inventory.api.asset(found.id).catch(() => null);
  if (!body.isConnected || !detail) return;
  draw(body, detail, toCtx(store));
}

// In the editor the guests that are drawn (embedded nodes) are managed in the "Hosted and host" section: here only
// the ones that exist in the inventory alone, without the form to add more.
// Without the scan nothing checks the assets (the state would always be "not monitored"), and without the
// dashboard there is no office screen to show them on: those parts of the section are left out.
const toCtx = (store) => ({
  api: store.inventory.api,
  readOnly: store.readOnly,
  dashboardUrl: store.inventory.dashboardUrl,
  editor: true,
  monitoring: store.monitoring,
  screen: !!store.inventory.dashboardUrl,
});

/**
 * The same editor outside the board (the dashboard's side panel): ctx = { api, readOnly, dashboardUrl, onChange }.
 * `detail` is what api.asset(id) returns.
 */
export function mountAssetEditor(body, detail, ctx) {
  draw(body, detail, { ...ctx, inline: true, screen: true });
}

function draw(body, detail, ctx) {
  const { api } = ctx;
  const asset = detail.asset;
  const editable = asset.can_edit && !ctx.readOnly;
  const pending = {};
  let timer = null;
  const status = h('p', { class: 'hint inv-saved', role: 'status' });

  const flush = async () => {
    const changes = { ...pending };
    for (const key of Object.keys(pending)) delete pending[key];
    try {
      await api.updateAsset(asset.id, changes);
      status.textContent = t("Salvato nell'inventario");
      status.classList.remove('warn');
      if (ctx.onChange) ctx.onChange(asset.id, changes);
    } catch (error) {
      status.textContent = error.message || t('Non salvato');
      status.classList.add('warn');
    }
  };
  const change = (key, value, immediate = false) => {
    pending[key] = value;
    clearTimeout(timer);
    timer = setTimeout(flush, immediate ? 0 : DEBOUNCE_MS);
  };

  const listed = ctx.editor ? detail.children.filter((child) => !child.node_id) : detail.children;
  const children = listed.map((child) =>
    h(
      'li',
      { class: 'inv-child' },
      h('span', { class: `inv-dot ${child.state}`, title: stateText(child) }),
      h('span', { class: 'inv-child-name' }, child.name),
      h(
        'span',
        { class: 'inv-child-kind' },
        [KIND_LABELS[child.kind] || child.kind, child.port ? `${child.port}/${child.protocol || 'tcp'}` : '']
          .filter(Boolean)
          .join(' · '),
      ),
      editable
        ? h(
            'button',
            {
              type: 'button',
              class: 'link',
              title: t("Togli dall'inventario"),
              onclick: async () => {
                await api.deleteAsset(child.id).catch(() => {});
                reload(body, asset.id, ctx);
              },
            },
            '×',
          )
        : null,
    ),
  );

  body.replaceChildren(
    ...[
      ctx.inline || !ctx.monitoring
        ? null
        : h(
            'p',
            { class: `inv-state ${asset.state}` },
            h('span', { class: `inv-dot ${asset.state}` }),
            stateText(asset),
          ),
      field(
        t("Tipo nell'inventario"),
        selectInput(
          Object.entries(KIND_LABELS).filter(([k]) => k !== 'service' || asset.kind === 'service' || !asset.node_id),
          asset.kind,
          (v) => change('kind', v, true),
        ),
      ),
      field(
        t('Responsabile'),
        textInput(asset.responsible, t('es. Mario Rossi, ufficio CED'), (v) => change('responsible', v)),
      ),
      field(
        t('Tag'),
        textInput((asset.tags || []).join(', '), t('es. produzione, critico'), (v) => change('tags', v)),
      ),
      field(
        t('Nome host'),
        textInput(asset.hostname, t('es. srv-db01.example.local'), (v) => change('hostname', v)),
      ),
      ctx.screen
        ? h(
            'label',
            { class: 'inv-check' },
            h('input', {
              type: 'checkbox',
              checked: asset.show_on_screen,
              onchange: (e) => change('show_on_screen', e.target.checked, true),
            }),
            h('span', null, t("Visibile sullo schermo dell'ufficio")),
          )
        : null,
      h('p', { class: 'hint' }, `${t('Origine')}: ${ORIGIN_LABELS[asset.origin] || asset.origin}`),
      ctx.editor && !children.length
        ? null
        : h(
            'div',
            { class: 'inv-hosted' },
            h('span', { class: 'lbl' }, ctx.editor ? t("Ospitati solo nell'inventario") : t('Ospitati')),
            children.length
              ? h('ul', { class: 'inv-children' }, children)
              : h('p', { class: 'hint' }, t('Nessuna macchina o servizio ospitato.')),
            editable && !ctx.editor ? addForm(asset, ctx, body) : null,
          ),
      status,
      ctx.dashboardUrl
        ? h(
            'a',
            {
              class: 'btn small',
              href: `${ctx.dashboardUrl}?board=${encodeURIComponent(asset.board)}&asset=${asset.id}`,
            },
            t('Apri nella dashboard'),
          )
        : null,
    ].filter(Boolean),
  );
  if (!editable)
    body.querySelectorAll('input, select').forEach((control) => {
      control.disabled = true;
    });
}

function addForm(host, ctx, body) {
  const name = textInput('', t('es. VM-web, nginx'), () => {});
  const port = textInput('', t('Porta'), () => {}, { inputmode: 'numeric', class: 'inv-port' });
  const kind = selectInput(
    HOSTED_KINDS.map((k) => [k, KIND_LABELS[k]]),
    'vm',
    (v) => {
      port.hidden = v !== 'service';
    },
  );
  port.hidden = true;
  const note = h('p', { class: 'hint warn', hidden: true });
  const add = h(
    'button',
    {
      type: 'button',
      class: 'btn small',
      onclick: async () => {
        const payload = { board: host.board, parent: host.id, name: name.value.trim(), kind: kind.value };
        if (kind.value === 'service') payload.port = Number(port.value) || null;
        try {
          await ctx.api.createAsset(payload);
          reload(body, host.id, ctx);
          if (ctx.onChange) ctx.onChange(host.id, { children: true });
        } catch (error) {
          note.hidden = false;
          note.textContent = error.message;
        }
      },
    },
    t('Aggiungi'),
  );
  return h('div', { class: 'inv-add' }, kind, name, port, add, note);
}

async function reload(body, id, ctx) {
  const detail = await ctx.api.asset(id).catch(() => null);
  if (detail && body.isConnected) draw(body, detail, ctx);
}
