// Moving data in and out of the browser: downloads, file picking, clipboard.

import { t } from './i18n.js';

export function downloadBlob(filename, content, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function readTextFile(file) {
  return file.text();
}

/** Copy text to the clipboard; resolves to false when the browser refuses. */
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** File-name friendly version of a board name. */
export function slug(name) {
  const cleaned = String(name || 'board')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return cleaned || 'board';
}

/** Parse a JSON export and check it looks like a board. Throws Error with a readable message. */
export function parseBoardJson(text) {
  let raw;
  try {
    raw = JSON.parse(text);
  } catch {
    throw new Error(t('Il file non è un JSON valido.'));
  }
  if (!raw || typeof raw !== 'object' || !Array.isArray(raw.nodes)) {
    throw new Error(t('Il file non contiene una lavagna (manca l’elenco dei nodi).'));
  }
  return raw;
}
