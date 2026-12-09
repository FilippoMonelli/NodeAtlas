// Names of the inventory states, kinds and origins (the same choices as inventory/models.py).

import { t } from './i18n.js';

export const KIND_LABELS = {
  physical_server: t('Server fisico'),
  vm: t('Macchina virtuale'),
  container: t('Container'),
  service: t('Servizio'),
  switch: t('Switch'),
  router: t('Router'),
  firewall: t('Firewall'),
  access_point: t('Access point / ponte radio'),
  client: t('Client'),
  other: t('Altro'),
};

/** What can be hosted by an asset, as offered by the "add" forms. */
export const HOSTED_KINDS = ['vm', 'container', 'service'];
export const HOST_KINDS = ['physical_server', 'vm', 'container'];

export const STATE_LABELS = {
  up: t('Attivo'),
  degraded: t('Degradato'),
  down: t('Non raggiungibile'),
  unknown: t('In attesa del primo controllo'),
  unmonitored: t('Non monitorato'),
};

export const ORIGIN_LABELS = {
  drawn: t('Disegnato'),
  discovered: t('Scoperto'),
  imported: t('Importato'),
  agent: t('Agente'),
  manual: t('Inserito a mano'),
};

/** Why the state shown is not the asset's own: "because of its host" or "because of what it hosts". */
export function reasonText(asset) {
  if (asset.state_reason === 'parent') return t("per lo stato dell'host");
  if (asset.state_reason === 'children') return t('per lo stato di ciò che ospita');
  return '';
}

export function stateText(asset) {
  const base = STATE_LABELS[asset.state] || asset.state;
  const reason = reasonText(asset);
  const latency =
    asset.own_state === 'up' || asset.own_state === 'degraded'
      ? asset.latency_ms != null
        ? ` · ${Math.round(asset.latency_ms)} ms`
        : ''
      : '';
  return `${base}${reason ? ` (${reason})` : ''}${latency}`;
}
