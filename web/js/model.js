// Board data model: creation, validation and the built-in example.
// A board is { kind, name, updated, nodes: [...], edges: [...] } (plain JSON).
// kind is 'backup' or 'network'. An edge may name the ports it is plugged into: fp / tp (1-based).
// An edge links two different nodes, except on a patch panel: two of its own ports (see validSelfLink).

import { KINDS, TYPES, isMonitorable } from './config.js';
import { t } from './i18n.js';
import { portCount, validHosts, validSelfLink } from './geometry.js';
import { clamp, num, uid } from './util.js';

/** @typedef {import('./types.js').Board} Board */
/** @typedef {import('./types.js').BoardNode} BoardNode */

/** @returns {import('./types.js').Schedule} */
export function defaultSchedule() {
  return { id: uid('s'), label: '', freq: 'daily', time: '22:00', days: [0, 1, 2, 3, 4], monthDay: 1, dur: 60 };
}

/**
 * @param {any} raw
 * @returns {import('./types.js').Schedule}
 */
export function normalizeSchedule(raw) {
  const s = raw || {};
  /** @type {number[]} */
  const days = Array.isArray(s.days)
    ? s.days.map(Number).filter((/** @type {number} */ d) => d >= 0 && d <= 6)
    : [0, 1, 2, 3, 4];
  return {
    id: String(s.id || uid('s')),
    label: String(s.label || ''),
    freq: ['daily', 'weekly', 'monthly'].includes(s.freq) ? s.freq : 'daily',
    time: /^\d{2}:\d{2}$/.test(s.time || '') ? s.time : '22:00',
    days,
    monthDay: s.monthDay === 'L' ? 'L' : clamp(Math.round(num(s.monthDay, 1)), 1, 31),
    dur: clamp(Math.round(num(s.dur, 60)), 5, 1440),
  };
}

/**
 * VLANs carried by a link: a de-duplicated list of ids that exist on the board.
 * Boards saved before multi-VLAN links have a single `vlan` string; it becomes a one-item list.
 * @param {{ vlans?: unknown, vlan?: unknown }} e
 * @param {Set<string>} vlanIds
 * @returns {string[]}
 */
export function edgeVlans(e, vlanIds) {
  const raw = Array.isArray(e.vlans) ? e.vlans : e.vlan ? [e.vlan] : [];
  /** @type {string[]} */
  const out = [];
  for (const v of raw) {
    const id = String(v == null ? '' : v);
    if (id && vlanIds.has(id) && !out.includes(id)) out.push(id);
  }
  return out;
}

export const MONITOR_METHODS = ['ping', 'tcp', 'http', 'https'];
/** The same rule as the server (boards/scan_logic.py, PATH_RE): a path the agent will be asked to request. */
export const MONITOR_PATH = /^\/[\p{L}\p{N}_\-./%?=&:~+,;@]{0,198}$/u;

/**
 * Live-status check of a node: { method: ping|tcp|http|https, port?, path? }, or null when the node is
 * not monitored. The scanner agent runs it against the node's IP address.
 * @param {any} raw
 * @returns {import('./types.js').Monitor | null}
 */
export function normalizeMonitor(raw) {
  if (!raw || typeof raw !== 'object' || !MONITOR_METHODS.includes(raw.method)) return null;
  /** @type {import('./types.js').Monitor} */
  const monitor = { method: raw.method };
  const port = Math.round(Number(raw.port));
  if (raw.method !== 'ping' && Number.isInteger(port) && port >= 1 && port <= 65535) monitor.port = port;
  if (
    (raw.method === 'http' || raw.method === 'https') &&
    typeof raw.path === 'string' &&
    MONITOR_PATH.test(raw.path)
  ) {
    monitor.path = raw.path;
  }
  return monitor;
}

/**
 * Accept any object that looks like a board and return a clean, complete one.
 * @param {any} raw
 * @returns {Board}
 */
export function normalize(raw) {
  const o = raw || {};
  /** @type {any[]} */
  const rawNodes = Array.isArray(o.nodes) ? o.nodes : [];
  const nodes = rawNodes
    .filter((n) => n && TYPES[n.type])
    .map((n, i) => {
      /** @type {BoardNode} */
      const node = {
        id: String(n.id || uid('n')),
        type: n.type,
        x: num(n.x, 0),
        y: num(n.y, 0),
        name: String(n.name || ''),
        ci: Number.isInteger(n.ci) ? ((n.ci % 8) + 8) % 8 : i % 8,
        fields: n.fields && typeof n.fields === 'object' ? { ...n.fields } : {},
        notes: String(n.notes || ''),
        custom: (Array.isArray(n.custom) ? n.custom : []).map((/** @type {any} */ c) => ({
          k: String((c && c.k) || ''),
          v: String((c && c.v) || ''),
        })),
      };
      if (n.ref && typeof n.ref === 'object' && /^[\w-]{1,64}$/.test(String(n.ref.board || ''))) {
        node.ref = {
          board: String(n.ref.board),
          node: /^[\w-]{1,64}$/.test(String(n.ref.node || '')) ? String(n.ref.node) : '',
          name: String(n.ref.name || '').slice(0, 160),
        };
      }
      const monitor = normalizeMonitor(n.monitor);
      if (monitor && isMonitorable(n.type)) node.monitor = monitor;
      // embedded in another node (a VM in its server): checked below, once every node is known
      if (typeof n.host === 'string' && /^[\w-]{1,64}$/.test(n.host)) node.host = n.host;
      if (
        n.type === 'subproject' &&
        n.sub &&
        typeof n.sub === 'object' &&
        /^[\w-]{1,64}$/.test(String(n.sub.board || ''))
      ) {
        node.sub = { board: String(n.sub.board) };
      }
      // inside a sub-project: a port of the parent's node, or a copy of one of the parent's nodes
      if (n.type === 'uplink') node.uplink = Number(n.uplink);
      else if (n.mirror && typeof n.mirror === 'object' && /^[\w-]{1,64}$/.test(String(n.mirror.node || ''))) {
        node.mirror = { node: String(n.mirror.node) };
      }
      if (n.type === 'job') {
        node.schedules = (Array.isArray(n.schedules) ? n.schedules : []).map(normalizeSchedule);
      }
      if (TYPES[n.type].ports) {
        node.ports = portCount(n);
        node.portLabels = Array.from({ length: node.ports }, (_, i) =>
          String((Array.isArray(n.portLabels) && n.portLabels[i]) || '').slice(0, 24),
        );
      }
      if (n.type === 'subproject' && Array.isArray(n.exposed)) {
        // ports ticked to appear inside the sub-project
        node.exposed = [...new Set(n.exposed.map(Number))]
          .filter((p) => Number.isInteger(p) && p >= 1 && p <= (node.ports || 0))
          .sort((a, b) => a - b);
      }
      return node;
    })
    .filter(
      (n) =>
        n.type !== 'uplink' ||
        (typeof n.uplink === 'number' && Number.isInteger(n.uplink) && n.uplink >= 1 && n.uplink <= 48),
    );

  // A board can be the sub-project of one node only: later duplicates lose the reference.
  /** @type {Set<string>} */
  const linked = new Set();
  for (const n of nodes) {
    if (!n.sub) continue;
    if (linked.has(n.sub.board)) delete n.sub;
    else linked.add(n.sub.board);
  }

  // a host that does not exist, cannot host that type or would make a loop: the node is just free
  const hosts = validHosts(nodes);
  for (const n of nodes) if (n.host && !hosts.has(n.id)) delete n.host;

  const byId = new Map(nodes.map((n) => [n.id, n]));
  /** @type {Set<string>} */
  const seen = new Set();
  /**
   * Port number of an edge end: an integer within the node's ports, otherwise null.
   * @param {BoardNode} node
   * @param {unknown} value
   */
  const port = (node, value) => {
    const p = Number(value);
    return Number.isInteger(p) && p >= 1 && p <= (node.ports || 0) ? p : null;
  };
  const vlans = normalizeVlans(o.vlans);
  const vlanIds = new Set(vlans.map((v) => v.id));
  /** @type {import('./types.js').Edge[]} */
  const edges = [];
  /** @type {any[]} */
  const rawEdges = Array.isArray(o.edges) ? o.edges : [];
  for (const e of rawEdges) {
    const fromNode = e && byId.get(e.from);
    const toNode = e && byId.get(e.to);
    if (!fromNode || !toNode) continue;
    const fp = port(fromNode, e.fp);
    const tp = port(toNode, e.tp);
    const self = e.from === e.to;
    if (self && !validSelfLink(fromNode, fp, tp)) continue;
    /** @type {import('./types.js').Edge} */
    const edge = {
      id: String(e.id || uid('e')),
      from: e.from,
      to: e.to,
      fp,
      tp,
      label: String(e.label || ''),
      note: String(e.note || ''),
      vlans: edgeVlans(e, vlanIds),
    };
    if (e.auto === true) edge.auto = true; // inside a sub-project: kept by the parent board
    // Two links between the same nodes are fine as long as they use different ports. A patch cord between
    // two ports of the same panel is the same cord whichever end is named first.
    // (a valid patch cord has both ports: see validSelfLink)
    const key = self
      ? `${edge.from}:${Math.min(Number(fp), Number(tp))}>${edge.to}:${Math.max(Number(fp), Number(tp))}`
      : `${edge.from}:${edge.fp}>${edge.to}:${edge.tp}`;
    if (seen.has(key)) continue;
    seen.add(key);
    edges.push(edge);
  }

  const kind = KINDS[o.kind] ? o.kind : 'backup';
  return {
    kind,
    name: String(o.name || KINDS[kind].defaultName),
    updated: o.updated || new Date().toISOString(),
    nodes,
    edges,
    vlans,
    zones: normalizeZones(o.zones),
  };
}

export const ZONE_MIN = { w: 160, h: 100 };

/**
 * Zones group nodes visually: { id, name, x, y, w, h, ci } with ci an index into VLAN_COLORS.
 * @param {any} raw
 * @returns {import('./types.js').Zone[]}
 */
export function normalizeZones(raw) {
  const seen = new Set();
  const out = [];
  for (const z of Array.isArray(raw) ? raw.slice(0, 200) : []) {
    if (!z || typeof z !== 'object') continue;
    let id = String(z.id || uid('z'));
    if (seen.has(id)) id = uid('z');
    seen.add(id);
    out.push({
      id,
      name: String(z.name || '').slice(0, 60),
      x: num(z.x, 0),
      y: num(z.y, 0),
      w: Math.max(ZONE_MIN.w, num(z.w, 320)),
      h: Math.max(ZONE_MIN.h, num(z.h, 220)),
      ci: Number.isInteger(z.ci) ? ((z.ci % 8) + 8) % 8 : out.length % 8,
    });
  }
  return out;
}

export const VLAN_COLORS = ['#2F6FDE', '#D9480F', '#2B8A3E', '#9C36B5', '#C2255C', '#0B7285', '#E67700', '#5C7CFA'];

/**
 * VLAN list of a board: { id: '10', name, subnet: '192.168.10.0/24', color }. Ids are unique.
 * @param {any} raw
 * @returns {import('./types.js').Vlan[]}
 */
export function normalizeVlans(raw) {
  const seen = new Set();
  const out = [];
  for (const v of Array.isArray(raw) ? raw : []) {
    const id = String((v && v.id) ?? '')
      .trim()
      .slice(0, 12);
    if (!id || seen.has(id)) continue;
    seen.add(id);
    out.push({
      id,
      name: String(v.name || '').slice(0, 40),
      subnet: String(v.subnet || '')
        .trim()
        .slice(0, 18),
      color: /^#[0-9a-fA-F]{6}$/.test(v.color || '') ? v.color : VLAN_COLORS[out.length % VLAN_COLORS.length],
    });
  }
  return out;
}

/**
 * @param {string} [kind]
 * @returns {Board}
 */
export function emptyBoard(kind = 'backup') {
  const k = /** @type {import('./types.js').BoardKind} */ (KINDS[kind] ? kind : 'backup');
  return {
    kind: k,
    name: KINDS[k].defaultName,
    updated: new Date().toISOString(),
    nodes: [],
    edges: [],
    vlans: [],
    zones: [],
  };
}

/**
 * Pick the calendar colour index (0-7) used by the fewest jobs so far.
 * @param {BoardNode[]} nodes
 */
export function nextColorIndex(nodes) {
  const counts = new Array(8).fill(0);
  for (const n of nodes) if (n.type === 'job') counts[n.ci] += 1;
  let best = 0;
  for (let i = 1; i < 8; i += 1) if (counts[i] < counts[best]) best = i;
  return best;
}

/**
 * A new node of `type` at (x, y), with the defaults of its type.
 * @param {string} type a key of TYPES
 * @param {number} x
 * @param {number} y
 * @param {BoardNode[]} existingNodes to pick a colour no other job uses
 * @returns {BoardNode}
 */
export function newNode(type, x, y, existingNodes) {
  /** @type {BoardNode} */
  const node = {
    id: uid('n'),
    type,
    x,
    y,
    name: TYPES[type].newName,
    ci: 0,
    fields: {},
    notes: '',
    custom: [],
  };
  if (type === 'job') {
    node.ci = nextColorIndex(existingNodes);
    node.schedules = [defaultSchedule()];
  }
  const spec = TYPES[type].ports;
  if (spec) {
    node.ports = spec.default;
    node.portLabels = new Array(spec.default).fill('');
  }
  if (type === 'switch') node.fields.mgmt = 'Managed';
  if (type === 'service') node.fields.proto = 'TCP';
  return node;
}

/**
 * The built-in example for a kind of board.
 * @param {string} kind
 * @returns {Board}
 */
export function sampleFor(kind) {
  return kind === 'network' ? sampleNetwork() : sample();
}

/**
 * A node of the examples below (normalize() fills in the rest).
 * @param {string} id
 * @param {string} type
 * @param {number} x
 * @param {number} y
 * @param {string} name
 * @param {Record<string, string>} [fields]
 * @param {object} [extra]
 */
function sampleNode(id, type, x, y, name, fields, extra) {
  return { id, type, x, y, name, ci: 0, fields: fields || {}, notes: '', custom: [], ...(extra || {}) };
}

/**
 * The backup example.
 * @returns {Board}
 */
export function sample() {
  const node = sampleNode;
  /** @type {(label: string, freq: string, time: string, dur: number, extra?: object) => object} */
  const schedule = (label, freq, time, dur, extra) => ({
    id: uid('s'),
    label,
    freq,
    time,
    dur,
    days: [0, 1, 2, 3, 4, 5, 6],
    monthDay: 1,
    ...(extra || {}),
  });

  const nodes = [
    node(
      'n1',
      'source',
      40,
      40,
      t('Cluster Proxmox'),
      { tech: t('VM di produzione'), size: t('3,2 TB'), where: t('CED'), crit: 'Alta' },
      {
        notes: t(
          'Esempio: sostituisci queste voci con le tue sorgenti.\nLe VM del gestionale sono quelle con il RTO più stretto.',
        ),
        custom: [
          { k: 'RPO', v: '30 h' },
          { k: 'RTO', v: '4 h' },
        ],
      },
    ),
    node('n2', 'source', 40, 184, t('File server'), {
      tech: t('Condivisioni degli uffici'),
      size: t('1,8 TB'),
      where: t('CED'),
      crit: 'Media',
    }),
    node('n3', 'source', 40, 328, t('Server di posta'), {
      tech: t('Caselle e archivi'),
      size: t('0,9 TB'),
      where: t('CED'),
      crit: 'Alta',
    }),
    node(
      'j1',
      'job',
      380,
      40,
      t('Backup VM notturno'),
      {
        sw: 'Proxmox Backup Server',
        mode: 'Incrementale',
        ret: t('7 giornalieri, 4 settimanali, 6 mensili'),
        enc: 'Sì',
        verify: 'Mensile',
      },
      {
        ci: 0,
        schedules: [
          schedule(t('Incrementale'), 'weekly', '22:00', 90, { days: [0, 1, 2, 3, 4, 5] }),
          schedule(t('Full domenicale'), 'weekly', '18:00', 240, { days: [6] }),
        ],
      },
    ),
    node(
      'j2',
      'job',
      380,
      184,
      t('Backup file server'),
      { sw: 'Restic', mode: 'Incrementale', ret: t('30 giornalieri, 12 mensili'), enc: 'Sì' },
      {
        ci: 1,
        schedules: [
          schedule(t('Incrementale'), 'daily', '23:30', 45),
          schedule(t('Full mensile'), 'monthly', '02:00', 180, { monthDay: 1 }),
        ],
      },
    ),
    node(
      'j3',
      'job',
      380,
      328,
      t('Backup posta'),
      { sw: t('Script di esportazione'), mode: 'Full', ret: t('14 giornalieri'), enc: 'No' },
      { ci: 2, schedules: [schedule(t('Full'), 'daily', '01:00', 30)] },
    ),
    node('r1', 'repo', 720, 112, t('NAS di sede'), {
      tech: t('NAS con RAID 6'),
      cap: '24 TB',
      where: t('CED'),
      immut: 'No',
      ret: t('Copie locali 30 giorni'),
    }),
    node('r2', 'repo', 720, 328, t('Disco su server secondario'), {
      tech: t('Disco dedicato'),
      cap: '12 TB',
      where: t('Sede distaccata'),
      immut: 'No',
      ret: t('14 giorni'),
    }),
    node(
      'j4',
      'job',
      1060,
      220,
      t('Replica fuori sede'),
      { sw: 'Rclone', mode: 'Replica', ret: t('12 mensili'), enc: 'Sì', verify: 'Trimestrale' },
      { ci: 3, schedules: [schedule(t('Replica settimanale'), 'weekly', '06:00', 480, { days: [5] })] },
    ),
    node('o1', 'offsite', 1400, 220, t('Storage S3 immutabile'), {
      tech: t('Object storage S3'),
      where: t('Datacenter esterno'),
      cap: '10 TB',
      immut: 'Sì',
      ret: t('12 mesi'),
    }),
  ];

  /** @type {(id: string, from: string, to: string, label?: string) => object} */
  const edge = (id, from, to, label) => ({ id, from, to, label: label || '', note: '' });
  const edges = [
    edge('e1', 'n1', 'j1', 'Agent'),
    edge('e2', 'n2', 'j2', 'SMB'),
    edge('e3', 'n3', 'j3'),
    edge('e4', 'j1', 'r1'),
    edge('e5', 'j2', 'r1'),
    edge('e6', 'j3', 'r2'),
    edge('e7', 'r1', 'j4', t('Replica')),
    edge('e8', 'r2', 'j4'),
    edge('e9', 'j4', 'o1', 'S3'),
  ];

  return normalize({ name: t('Schema dei backup – esempio'), nodes, edges });
}

/**
 * The network example: firewall, switch, access point and some clients.
 * @returns {Board}
 */
export function sampleNetwork() {
  const node = sampleNode;
  const nodes = [
    node(
      'fw',
      'firewall',
      360,
      0,
      t('Firewall di sede'),
      { model: 'Netgate 4100', sw: 'OPNsense', ip: '192.168.1.1', wan: 'FTTH 1 Gb/s', where: t('CED') },
      {
        notes: t('Esempio: sostituisci queste voci con la tua rete.'),
        ports: 4,
        portLabels: ['WAN', 'LAN', 'DMZ', ''],
      },
    ),
    node(
      'sw1',
      'switch',
      330,
      230,
      t('Switch core'),
      {
        mgmt: 'Managed',
        model: 'HPE 1920S 24G',
        speed: '1 Gb/s',
        poe: 'No',
        ip: '192.168.1.2',
        where: t('Armadio CED'),
      },
      {
        ports: 24,
        portLabels: [
          t('Uplink FW'),
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
          '',
        ],
      },
    ),
    node(
      'sw2',
      'switch',
      760,
      230,
      t('Switch ufficio'),
      { mgmt: 'Unmanaged', model: 'TP-Link TL-SG108PE', speed: '1 Gb/s', poe: 'No', where: t('Ufficio anagrafe') },
      { ports: 8 },
    ),
    node(
      'ap1',
      'ap',
      40,
      250,
      t('AP corridoio'),
      {
        model: 'Ubiquiti U6-Pro',
        std: 'Wi-Fi 6',
        ssid: 'Ente-Interno',
        ip: '192.168.1.20',
        poe: 'Sì',
        where: t('Primo piano'),
      },
      { ports: 1 },
    ),
    node('c1', 'client', 40, 610, t('Server gestionale'), {
      ctype: 'Server',
      ip: '192.168.1.10',
      vlan: '10',
      where: t('CED'),
    }),
    node('c2', 'client', 330, 560, t('NAS backup'), { ctype: 'NAS', ip: '192.168.1.11', vlan: '10', where: t('CED') }),
    node('c3', 'client', 640, 480, t('PC anagrafe 1'), {
      ctype: 'PC fisso',
      ip: '192.168.20.31',
      vlan: '20',
      where: t('Anagrafe'),
    }),
    node('c4', 'client', 900, 480, t('Stampante anagrafe'), {
      ctype: 'Stampante',
      ip: '192.168.20.50',
      vlan: '20',
      where: t('Anagrafe'),
    }),
    node('c5', 'client', 40, 450, t('Notebook ospiti'), { ctype: 'Notebook', where: 'Wi-Fi' }),
  ];
  /**
   * @param {string} id
   * @param {string} from
   * @param {number | null} fp
   * @param {string} to
   * @param {number | null} tp
   * @param {string} [label]
   */
  const edge = (id, from, fp, to, tp, label) => ({
    id,
    from,
    fp,
    to,
    tp,
    label: label || '',
    note: '',
    vlans: /** @type {string[]} */ ([]),
  });
  const edges = [
    edge('e1', 'fw', 2, 'sw1', 1, t('Trunk')),
    edge('e2', 'sw1', 2, 'sw2', 1, '1G'),
    edge('e3', 'sw1', 3, 'ap1', 1, 'PoE'),
    edge('e4', 'sw1', 4, 'c1', null),
    edge('e5', 'sw1', 5, 'c2', null),
    edge('e6', 'sw2', 2, 'c3', null),
    edge('e7', 'sw2', 3, 'c4', null),
    edge('e8', 'ap1', null, 'c5', null, 'Wi-Fi'),
  ];
  const vlans = [
    { id: '10', name: t('Server'), subnet: '192.168.1.0/24' },
    { id: '20', name: t('Anagrafe'), subnet: '192.168.20.0/24' },
  ];
  edges[3].vlans = ['10'];
  edges[4].vlans = ['10'];
  edges[5].vlans = ['20'];
  edges[6].vlans = ['20'];
  return normalize({ kind: 'network', name: t('Schema di rete – esempio'), nodes, edges, vlans });
}
