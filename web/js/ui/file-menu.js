// The "File" drop-down: export, import, new board, load the example.

import { KINDS } from '../config.js';
import { copyText, downloadBlob, parseBoardJson, readTextFile, slug } from '../files.js';
import { boardToPdf, boardToPng, boardToSvg } from '../export.js';
import { inventoryRows, linkRows, toCsv } from '../inventory.js';
import { emptyBoard, sampleFor } from '../model.js';
import { t } from '../i18n.js';

export function createFileMenu({ store, notify }) {
  const $ = (id) => document.getElementById(id);
  const menu = /** @type {HTMLDetailsElement} */ ($('fileMenu'));
  const input = /** @type {HTMLInputElement} */ ($('fileIn'));
  const close = () => {
    menu.open = false;
  };

  $('mJson').addEventListener('click', () => {
    close();
    downloadBlob(`${slug(store.state.name)}.json`, JSON.stringify(store.serialize(), null, 2), 'application/json');
  });

  $('mSvg').addEventListener('click', () => {
    close();
    const svg = boardToSvg(store);
    if (!svg) {
      notify(t('La lavagna è vuota, niente da esportare.'));
      return;
    }
    downloadBlob(`${slug(store.state.name)}.svg`, svg, 'image/svg+xml');
  });

  async function rasterExport(make, ext) {
    close();
    try {
      const blob = await make(store);
      if (!blob) {
        notify(t('La lavagna è vuota, niente da esportare.'));
        return;
      }
      downloadBlob(`${slug(store.state.name)}.${ext}`, blob, blob.type);
    } catch (error) {
      notify(error.message);
    }
  }
  $('mPng').addEventListener('click', () => rasterExport(boardToPng, 'png'));
  $('mPdf').addEventListener('click', () => rasterExport(boardToPdf, 'pdf'));

  function csvExport(rows, suffix) {
    close();
    if (!store.nodes.length) {
      notify(t('La lavagna è vuota, niente da esportare.'));
      return;
    }
    downloadBlob(`${slug(store.state.name)}-${suffix}.csv`, toCsv(rows(store.state)), 'text/csv;charset=utf-8');
  }
  $('mInv').addEventListener('click', () => csvExport(inventoryRows, 'inventario'));
  $('mLinks').addEventListener('click', () => csvExport(linkRows, 'collegamenti'));

  $('mCopy').addEventListener('click', async () => {
    close();
    const ok = await copyText(JSON.stringify(store.serialize(), null, 2));
    notify(ok ? t('JSON copiato negli appunti.') : t('Il browser non permette di copiare negli appunti.'));
  });

  $('mImport').addEventListener('click', () => {
    close();
    input.click();
  });
  input.addEventListener('change', async () => {
    const file = input.files && input.files[0];
    input.value = '';
    if (!file) return;
    try {
      const raw = parseBoardJson(await readTextFile(file));
      const kind = KINDS[raw.kind] ? raw.kind : 'backup';
      if (kind !== store.state.kind) {
        throw new Error(
          t('Il file è uno {kind}: non si può importare in questa lavagna.', { kind: KINDS[kind].label.toLowerCase() }),
        );
      }
      // A sub-project link belongs to this board in the database (one parent per board): never imported.
      const hadLinks = (raw.nodes || []).some((n) => n && n.sub);
      for (const n of raw.nodes || []) if (n && n.sub) delete n.sub;
      store.replace(raw);
      notify(
        hadLinks
          ? t('Importata la lavagna da {name}. I collegamenti ai sotto-progetti non vengono importati.', {
              name: file.name,
            })
          : t('Importata la lavagna da {name}.', { name: file.name }),
      );
    } catch (error) {
      notify(error.message);
    }
  });

  $('mNew').addEventListener('click', () => {
    close();
    if (
      store.nodes.length &&
      !window.confirm(t('Sostituire la lavagna attuale con una vuota? Puoi annullare con Ctrl+Z.'))
    )
      return;
    store.replace(emptyBoard(store.state.kind));
  });
  $('mSample').addEventListener('click', () => {
    close();
    if (
      store.nodes.length &&
      !window.confirm(t('Sostituire la lavagna attuale con l’esempio? Puoi annullare con Ctrl+Z.'))
    )
      return;
    store.replace(sampleFor(store.state.kind));
  });
}
