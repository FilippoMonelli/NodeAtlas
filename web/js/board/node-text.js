// The texts drawn inside a node: subtitle, summary line, name, what a sub-project holds.

import { TYPES } from '../config.js';
import { portCount } from '../geometry.js';
import { describeSchedule } from '../schedule.js';
import { t, tn } from '../i18n.js';

/** What a sub-project node says about the board it stands for. */
export function subState(node, info) {
  if (!node.sub) return { state: 'none', text: t('Nessuna lavagna collegata') };
  if (!info) return { state: 'loading', text: t('Carico la lavagna collegata…') };
  if (info.status === 'denied') return { state: 'denied', text: t('Accesso non consentito') };
  if (info.status === 'missing') return { state: 'broken', text: t('La lavagna collegata non esiste più') };
  return { state: 'ok', text: info.name || t('Lavagna collegata') };
}

export function subtitle(node, info) {
  const f = node.fields || {};
  if (node.type === 'subproject') return subState(node, info).text;
  if (node.type === 'uplink') return t('Porta {port} nel progetto padre', { port: node.uplink });
  if (node.type === 'client') return [f.ctype, f.ip].filter(Boolean).join(' · ');
  if (node.type === 'switch') return [f.mgmt, f.model].filter(Boolean).join(' · ');
  if (node.type === 'firewall') return [f.model, f.sw].filter(Boolean).join(' · ');
  if (node.type === 'ap') return [f.model, f.std].filter(Boolean).join(' · ');
  if (node.type === 'radiolink')
    return [f.model, f.mode ? t(f.mode) : '', f.role ? t(f.role) : ''].filter(Boolean).join(' · ');
  if (node.type === 'internet') return [f.provider, f.line].filter(Boolean).join(' · ');
  if (node.type === 'router') return [f.model, f.sw].filter(Boolean).join(' · ');
  if (node.type === 'server') return [f.role, f.os].filter(Boolean).join(' · ');
  if (node.type === 'vm') return [f.role, f.os].filter(Boolean).join(' · ');
  if (node.type === 'container') return [f.image, f.runtime].filter(Boolean).join(' · ');
  if (node.type === 'service')
    return [f.sw, f.port ? `${f.port}/${(f.proto || 'TCP').toLowerCase()}` : ''].filter(Boolean).join(' · ');
  if (node.type === 'patchpanel') return [f.cable, f.ref].filter(Boolean).join(' · ');
  if (node.type === 'phone') return [f.ext ? t('int. {ext}', { ext: f.ext }) : '', f.model].filter(Boolean).join(' · ');
  if (node.type === 'source') return f.tech || '';
  if (node.type === 'job') return [f.sw, f.mode].filter(Boolean).join(' · ');
  if (node.type === 'repo') return [f.tech, f.cap].filter(Boolean).join(' · ');
  return [f.tech, f.where].filter(Boolean).join(' · ');
}

const CRIT = { Bassa: 'bassa', Media: 'media', Alta: 'alta' };

export function summary(node, info) {
  const f = node.fields || {};
  if (node.type === 'subproject') {
    const counts =
      info && info.status === 'ok' && Number.isInteger(info.nodes)
        ? `${tn('{n} nodo', '{n} nodi', info.nodes)} · ${t('{n} coll.', { n: info.edges })} · `
        : '';
    return `${counts}${tn('{n} porta', '{n} porte', portCount(node))}`;
  }
  if (node.type === 'uplink') return info && info.parentName ? t('Da «{board}»', { board: info.parentName }) : '—';
  if (node.type === 'client') return [f.vlan ? `VLAN ${f.vlan}` : '', f.where].filter(Boolean).join(' · ') || '—';
  if (node.type === 'switch') {
    return [tn('{n} porta', '{n} porte', portCount(node)), f.speed, f.poe === 'Sì' ? 'PoE' : '', f.ip]
      .filter(Boolean)
      .join(' · ');
  }
  if (node.type === 'firewall')
    return [tn('{n} porta', '{n} porte', portCount(node)), f.ip].filter(Boolean).join(' · ');
  if (node.type === 'ap') return [f.ssid ? `SSID ${f.ssid}` : '', f.ip].filter(Boolean).join(' · ') || '—';
  if (node.type === 'radiolink') return [f.freq, f.dist, f.speed, f.ip].filter(Boolean).join(' · ') || '—';
  if (node.type === 'internet') return [f.speed, f.ip].filter(Boolean).join(' · ') || '—';
  if (node.type === 'router') return [tn('{n} porta', '{n} porte', portCount(node)), f.ip].filter(Boolean).join(' · ');
  if (node.type === 'vm')
    return [f.ip, f.cpu ? `${f.cpu} vCPU` : '', f.ram, f.platform].filter(Boolean).join(' · ') || '—';
  if (node.type === 'container') return [f.ip, f.ports].filter(Boolean).join(' · ') || '—';
  if (node.type === 'service') return f.url || '—';
  if (node.type === 'server')
    return [t('{n} NIC', { n: portCount(node) }), f.ip, f.vlan ? `VLAN ${f.vlan}` : ''].filter(Boolean).join(' · ');
  if (node.type === 'patchpanel')
    return [tn('{n} porta', '{n} porte', portCount(node)), f.where].filter(Boolean).join(' · ');
  if (node.type === 'phone') return [f.ip, f.vlan ? `VLAN ${f.vlan}` : ''].filter(Boolean).join(' · ') || '—';
  if (node.type === 'job') {
    const schedules = node.schedules || [];
    if (!schedules.length) return t('Nessuna pianificazione');
    return schedules.length === 1 ? describeSchedule(schedules[0]) : t('{n} pianificazioni', { n: schedules.length });
  }
  if (node.type === 'source') {
    return (
      [f.size, f.crit ? t('criticità {level}', { level: CRIT[f.crit] ? t(CRIT[f.crit]) : f.crit.toLowerCase() }) : '']
        .filter(Boolean)
        .join(' · ') || '—'
    );
  }
  const parts = [];
  if (f.immut === 'Sì') parts.push(t('immutabile'));
  if (f.ret) parts.push(f.ret);
  return parts.join(' · ') || '—';
}

/** Name shown on a node; a port of the level above without a name is called by its number. */
export function displayName(node) {
  if (node.name) return node.name;
  return node.type === 'uplink' ? t('Porta {n}', { n: node.uplink }) : t('Senza nome');
}

/** What the sub-project links, inside, to one port of its node: "Core (p.5), NAS" (from the server). */
export function insideText(info, port) {
  const peers = info && info.ports ? info.ports[String(port)] : null;
  if (!peers || !peers.length) return '';
  return peers
    .map((p) => `${p.name || (TYPES[p.type] ? TYPES[p.type].label : '?')}${p.port ? ` (p.${p.port})` : ''}`)
    .join(', ');
}
