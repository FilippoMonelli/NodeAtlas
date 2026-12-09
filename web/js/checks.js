// Consistency checks on the backup graph. Pure functions, no DOM.

import { evaluate321, evaluateRpo, evaluateSpace, overlapsOnRepo } from './analysis.js';
import { TYPES } from './config.js';
import { buildGraph, portUsage, spread } from './graph.js';
import { formatDuration, formatGb } from './units.js';
import { locale, t, tn } from './i18n.js';
import { inSubnet, parseCidr, parseIPv4 } from './netaddr.js';

const nodeName = (n) => n.name || TYPES[n.type].label;

/**
 * Returns a list of { id, text } problems found in the board:
 *  - sources whose data never reaches a job, a repository or an offsite copy
 *  - jobs without source, destination or schedule
 */
export function runChecks(board) {
  return board.kind === 'network' ? runNetworkChecks(board) : runBackupChecks(board);
}

/**
 * Problems in a network schema:
 *  - devices with no link at all
 *  - devices that cannot reach a firewall (when the schema has one)
 *  - an unmanaged switch with more than one link on the same port
 */
export function runNetworkChecks(board) {
  const problems = [];
  const { neighbours } = buildGraph(board);
  const ports = portUsage(board.edges);

  const firewalls = board.nodes.filter((n) => n.type === 'firewall');
  // What is inside a sub-project, or outside it (a port of the level above), cannot be seen from here: it counts
  // as a possible way to a firewall.
  const outside = (n) => n.type === 'subproject' || n.type === 'uplink';
  const reachable = spread(
    neighbours,
    [...firewalls, ...board.nodes.filter(outside)].map((n) => n.id),
  );

  for (const n of board.nodes) {
    if (outside(n)) continue;
    if (!(neighbours.get(n.id) || []).length) {
      problems.push({ id: n.id, text: t('{name}: nessun collegamento', { name: nodeName(n) }) });
    } else if (firewalls.length && !reachable.has(n.id)) {
      problems.push({ id: n.id, text: t('{name}: nessun percorso verso un firewall', { name: nodeName(n) }) });
    }

    if (n.type === 'switch' && (n.fields || {}).mgmt === 'Unmanaged') {
      const shared = [...(ports.get(n.id) || [])].filter(([, count]) => count > 1).map(([port]) => port);
      if (shared.length) {
        problems.push({
          id: n.id,
          text: t('{name}: switch non gestito con più collegamenti sulla porta {ports} (rischio di loop)', {
            name: nodeName(n),
            ports: shared.join(', '),
          }),
        });
      }
    }
  }
  problems.push(...ipProblems(board), ...vlanProblems(board));
  return problems;
}

/** Devices whose VLAN is not defined on the board, or whose IP is outside the VLAN's subnet. */
export function vlanProblems(board) {
  const vlans = board.vlans || [];
  if (!vlans.length) return [];
  const problems = [];
  const byId = new Map(vlans.map((v) => [v.id, v]));
  for (const n of board.nodes) {
    const f = n.fields || {};
    const id = String(f.vlan || '').trim();
    if (!id) continue;
    const name = nodeName(n);
    const vlan = byId.get(id);
    if (!vlan) {
      problems.push({ id: n.id, text: t('{name}: la VLAN {id} non è tra quelle definite', { name, id }) });
      continue;
    }
    const ip = String(f.ip || '').trim();
    if (ip && vlan.subnet && parseCidr(vlan.subnet) && parseIPv4(ip) !== null && !inSubnet(ip, vlan.subnet)) {
      problems.push({
        id: n.id,
        text: t('{name}: IP {ip} fuori dalla subnet {subnet} della VLAN {id}', { name, ip, subnet: vlan.subnet, id }),
      });
    }
  }
  return problems;
}

/** Invalid and duplicated IP addresses (the "ip" field of every node). */
export function ipProblems(board) {
  const problems = [];
  const owners = new Map();
  for (const n of board.nodes) {
    const ip = String((n.fields || {}).ip || '').trim();
    if (!ip) continue;
    if (parseIPv4(ip) === null) {
      problems.push({ id: n.id, text: t("{name}: l'indirizzo IP «{ip}» non è valido", { name: nodeName(n), ip }) });
      continue;
    }
    if (!owners.has(ip)) owners.set(ip, []);
    owners.get(ip).push(n);
  }
  for (const [ip, nodes] of owners) {
    if (nodes.length < 2) continue;
    for (const n of nodes) {
      const others = nodes
        .filter((o) => o !== n)
        .map(nodeName)
        .join(', ');
      problems.push({ id: n.id, text: t('{name}: IP {ip} già usato da {others}', { name: nodeName(n), ip, others }) });
    }
  }
  return problems;
}

function runBackupChecks(board) {
  const graph = buildGraph(board);
  /** Node types reachable by following the arrows from `startId`. */
  const reachableTypes = (startId) => new Set([...graph.reach(startId)].map((id) => graph.byId.get(id).type));

  const problems = [];
  for (const n of board.nodes) {
    const name = nodeName(n);

    if (n.type === 'source') {
      const reached = reachableTypes(n.id);
      if (reached.has('subproject') || reached.has('uplink')) continue; // the rest of the chain lives in another board
      if (!reached.has('job')) problems.push({ id: n.id, text: t('{name}: nessun job di backup collegato', { name }) });
      else if (!reached.has('repo'))
        problems.push({ id: n.id, text: t('{name}: nessun repository di destinazione', { name }) });
      else if (!reached.has('offsite')) problems.push({ id: n.id, text: t('{name}: nessuna copia offsite', { name }) });
    }

    if (n.type === 'job') {
      if (!graph.incoming.get(n.id).length)
        problems.push({ id: n.id, text: t('{name}: nessuna sorgente collegata', { name }) });
      if (!graph.next.get(n.id).length)
        problems.push({ id: n.id, text: t('{name}: nessuna destinazione collegata', { name }) });
      if (!(n.schedules || []).length) problems.push({ id: n.id, text: t('{name}: nessuna pianificazione', { name }) });
    }

    if (n.type === 'source') {
      const rule = evaluate321(board, n.id, graph);
      if (rule.destinations.length) {
        if (!rule.enoughCopies) {
          problems.push({
            id: n.id,
            text: tn(
              '{name}: 3-2-1, solo {n} copia dei dati (ne servono almeno 3)',
              '{name}: 3-2-1, solo {n} copie dei dati (ne servono almeno 3)',
              rule.copies,
              { name },
            ),
          });
        }
        if (!rule.enoughMedia && !rule.unknownMedia && rule.destinations.length > 1) {
          problems.push({
            id: n.id,
            text: t('{name}: 3-2-1, tutte le copie sono sullo stesso tipo di supporto', { name }),
          });
        } else if (rule.unknownMedia) {
          problems.push({
            id: n.id,
            text: t('{name}: 3-2-1, supporto non indicato su una delle destinazioni', { name }),
          });
        }
      }
      const rpo = evaluateRpo(board, n.id);
      if (rpo && !rpo.ok) {
        problems.push({
          id: n.id,
          text: t('{name}: RPO dichiarato {declared}, ma tra due backup passano fino a {gap}', {
            name,
            declared: rpo.declaredText,
            gap: formatDuration(rpo.gap),
          }),
        });
      }
    }

    if (n.type === 'repo' || n.type === 'offsite') {
      const space = evaluateSpace(board, n.id, graph);
      if (space && space.capacityGb && space.dataGb) {
        if (space.ratio > 1) {
          problems.push({
            id: n.id,
            text: t('{name}: i dati collegati ({data}) superano la capacità ({capacity})', {
              name,
              data: formatGb(space.dataGb),
              capacity: formatGb(space.capacityGb),
            }),
          });
        } else if (space.ratio > 0.7) {
          problems.push({
            id: n.id,
            text: t('{name}: i dati collegati occupano il {percent}% della capacità, poco margine per la retention', {
              name,
              percent: Math.round(space.ratio * 100),
            }),
          });
        }
      }
    }

    if (n.type === 'repo') {
      for (const o of overlapsOnRepo(board, n.id)) {
        problems.push({
          id: n.id,
          text: t('{name}: «{a}» e «{b}» scrivono insieme (es. {date})', {
            name,
            a: o.a.name,
            b: o.b.name,
            date: o.date.toLocaleDateString(locale(), { weekday: 'short', day: 'numeric', month: 'short' }),
          }),
        });
      }
    }
  }
  return problems;
}
