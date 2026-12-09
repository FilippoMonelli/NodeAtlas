// Constants shared by the whole frontend: node geometry, node types and their fields.

import { t } from './i18n.js';

/** Node size in board units. */
export const W = 236;
export const H = 88;

export const DAYS = [t('Lun'), t('Mar'), t('Mer'), t('Gio'), t('Ven'), t('Sab'), t('Dom')];

/** Fonts used inside the SVG, needed to measure text before drawing it. */
export const FONTS = {
  name: '600 13.5px "IBM Plex Sans", system-ui, sans-serif',
  sub: '400 11.5px "IBM Plex Sans", system-ui, sans-serif',
  meta: '400 10.5px "IBM Plex Mono", monospace',
  label: '500 10.5px "IBM Plex Mono", monospace',
};

/** Icon paths on a 24x24 grid (Feather icons, MIT licence). */
export const GLYPHS = {
  source:
    '<rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
  job: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  repo: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>',
  offsite: '<path d="M18 10h-1.26A8 8 0 1 0 9 20h9a5 5 0 0 0 0-10z"/>',
  client: '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>',
  switch: '<rect x="2" y="7" width="20" height="10" rx="2"/><path d="M6 11v2M10 11v2M14 11v2M18 11v2"/>',
  firewall: '<path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z"/><path d="M4 11h16M12 5v6M8 15h8"/>',
  ap: '<path d="M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0"/><circle cx="12" cy="19.5" r="1" fill="currentColor"/><path d="M2 9a14 14 0 0 1 20 0"/>',
  radiolink:
    '<circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49M7.76 16.24a6 6 0 0 1 0-8.49M19.07 4.93a10 10 0 0 1 0 14.14M4.93 19.07a10 10 0 0 1 0-14.14"/>',
  internet:
    '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
  router:
    '<rect x="2" y="14" width="20" height="7" rx="2"/><path d="M6 17.5h.01M10 17.5h.01M7 14l-2-5M17 14l2-5M12 14V6"/>',
  server:
    '<rect x="3" y="3" width="18" height="7" rx="1"/><rect x="3" y="14" width="18" height="7" rx="1"/><path d="M7 6.5h.01M7 17.5h.01M11 6.5h6M11 17.5h6"/>',
  patchpanel:
    '<rect x="2" y="8" width="20" height="8" rx="1"/><path d="M6 12h.01M9 12h.01M12 12h.01M15 12h.01M18 12h.01"/>',
  uplink: '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><path d="M10 17l5-5-5-5"/><path d="M15 12H3"/>',
  subproject:
    '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 17.5h7M17.5 14v7"/>',
  vm: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M7 20h10M9 16v4M15 16v4"/><path d="M8 8h8M8 12h5"/>',
  container: '<path d="M21 16V8l-9-5-9 5v8l9 5z"/><path d="M3.3 7.6 12 12.5l8.7-4.9M12 22V12.5"/>',
  service:
    '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
  phone:
    '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/>',
};

/**
 * Select options. The stored value stays the Italian text; only the shown label is translated.
 * '' (no choice) stays a plain string: the select shows it as a dash.
 */
/** @type {(values: string[]) => (string | [string, string])[]} */
const opts = (values) => values.map((v) => (v ? [v, t(v)] : v));

const YESNO = ['', 'Sì', 'No'];

/**
 * A field of a node type: `k` is its key in node.fields.
 * @typedef {object} FieldSpec
 * @property {string} k
 * @property {string} label
 * @property {string} [ph] placeholder of a text input
 * @property {(string | [string, string])[]} [options] a select: stored value, or [stored value, shown label]
 */

/**
 * @typedef {object} TypeSpec
 * @property {'backup' | 'network' | 'both' | 'managed'} group which boards offer it ('managed': none, see uplink)
 * @property {string} label
 * @property {string} newName name of a new node
 * @property {FieldSpec[]} fields
 * @property {{ min: number, max: number, default: number, label: string }} [ports] types with numbered ports
 */

/**
 * Node types. `fields` drives the inspector form: a field with `options` is a
 * select, any other is a text input.
 * @type {Record<string, TypeSpec>}
 */
export const TYPES = {
  source: {
    group: 'backup',
    label: t('Sorgente'),
    newName: t('Nuova sorgente'),
    fields: [
      { k: 'tech', label: t('Tecnologia o ruolo'), ph: t('es. VM di produzione, database, file server') },
      { k: 'size', label: t('Dati da proteggere'), ph: t('es. 2,4 TB') },
      { k: 'where', label: t('Sede'), ph: t('es. CED, sede distaccata') },
      { k: 'crit', label: t('Criticità'), options: opts(['', 'Bassa', 'Media', 'Alta']) },
    ],
  },
  job: {
    group: 'backup',
    label: t('Job'),
    newName: t('Nuovo job'),
    fields: [
      { k: 'sw', label: t('Software'), ph: t('es. Veeam, Proxmox Backup Server, Restic') },
      {
        k: 'mode',
        label: t('Modalità'),
        options: opts(['', 'Incrementale', 'Full', 'Sintetico', 'Differenziale', 'Snapshot', 'Replica']),
      },
      { k: 'ret', label: t('Retention'), ph: t('es. 14 giornalieri, 4 settimanali, 12 mensili') },
      { k: 'enc', label: t('Cifratura'), options: opts(['', 'Sì', 'No']) },
      { k: 'verify', label: t('Verifica del restore'), ph: t('es. mensile, automatica') },
    ],
  },
  repo: {
    group: 'backup',
    label: t('Repository'),
    newName: t('Nuovo repository'),
    fields: [
      { k: 'tech', label: t('Tipo'), ph: t('es. NAS, disco USB, nastro LTO') },
      { k: 'cap', label: t('Capacità'), ph: t('es. 24 TB') },
      { k: 'where', label: t('Sede'), ph: t('es. CED, armadio ignifugo') },
      { k: 'immut', label: t('Immutabilità'), options: opts(['', 'Sì', 'No']) },
      { k: 'ret', label: t('Retention'), ph: t('es. 30 giorni') },
    ],
  },
  offsite: {
    group: 'backup',
    label: t('Copia offsite'),
    newName: t('Nuova copia offsite'),
    fields: [
      { k: 'tech', label: t('Provider o supporto'), ph: t('es. S3 compatibile, nastri in cassaforte') },
      { k: 'where', label: t('Sede'), ph: t('es. datacenter esterno') },
      { k: 'cap', label: t('Spazio'), ph: t('es. 10 TB') },
      { k: 'immut', label: t('Immutabilità'), options: opts(['', 'Sì', 'No']) },
      { k: 'ret', label: t('Retention'), ph: t('es. 12 mesi') },
    ],
  },
};

Object.assign(TYPES, {
  client: {
    group: 'network',
    label: t('Client'),
    newName: t('Nuovo client'),
    fields: [
      {
        k: 'ctype',
        label: t('Tipologia'),
        options: opts([
          '',
          'PC fisso',
          'Notebook',
          'Server',
          'Stampante',
          'Telefono IP',
          'Smartphone / tablet',
          'Telecamera IP',
          'NAS',
          'Dispositivo IoT',
          'Altro',
        ]),
      },
      { k: 'ip', label: t('Indirizzo IP'), ph: t('es. 192.168.10.25') },
      { k: 'mac', label: t('MAC'), ph: t('es. 00:1A:2B:3C:4D:5E') },
      { k: 'vlan', label: t('VLAN'), ph: t('es. 10 (uffici)') },
      { k: 'where', label: t('Posizione'), ph: t('es. Ufficio anagrafe, stanza 3') },
    ],
  },
  switch: {
    group: 'network',
    label: t('Switch'),
    newName: t('Nuovo switch'),
    ports: { min: 1, max: 96, default: 24, label: t('Porte') },
    fields: [
      { k: 'mgmt', label: t('Tipologia'), options: opts(['Managed', 'Unmanaged']) },
      { k: 'model', label: t('Modello'), ph: t('es. HPE 1920S 24G') },
      { k: 'speed', label: t('Velocità porte'), options: opts(['', '100 Mb/s', '1 Gb/s', '2,5 Gb/s', '10 Gb/s']) },
      { k: 'poe', label: t('PoE'), options: opts(YESNO) },
      { k: 'ip', label: t('IP di gestione'), ph: t('es. 192.168.1.2') },
      { k: 'where', label: t('Posizione'), ph: t('es. Armadio rack CED') },
    ],
  },
  firewall: {
    group: 'network',
    label: t('Firewall'),
    newName: t('Nuovo firewall'),
    ports: { min: 1, max: 48, default: 4, label: t('Porte') },
    fields: [
      { k: 'model', label: t('Modello'), ph: t('es. Netgate 6100') },
      { k: 'sw', label: t('Software'), ph: t('es. OPNsense, FortiOS') },
      { k: 'ip', label: t('IP di gestione'), ph: t('es. 192.168.1.1') },
      { k: 'wan', label: t('Collegamento WAN'), ph: t('es. FTTH 1 Gb/s, PPPoE') },
      { k: 'where', label: t('Posizione'), ph: t('es. CED') },
    ],
  },
  ap: {
    group: 'network',
    label: t('Access point'),
    newName: t('Nuovo access point'),
    ports: { min: 1, max: 4, default: 1, label: t('Porte LAN') },
    fields: [
      { k: 'model', label: t('Modello'), ph: t('es. Ubiquiti U6-Pro') },
      {
        k: 'std',
        label: t('Standard Wi-Fi'),
        options: opts(['', 'Wi-Fi 4', 'Wi-Fi 5', 'Wi-Fi 6', 'Wi-Fi 6E', 'Wi-Fi 7']),
      },
      { k: 'ssid', label: t('SSID'), ph: t('es. Ente-Interno, Ospiti') },
      { k: 'ip', label: t('IP di gestione'), ph: t('es. 192.168.1.20') },
      { k: 'poe', label: t('Alimentazione PoE'), options: opts(YESNO) },
      { k: 'where', label: t('Posizione'), ph: t('es. Corridoio primo piano') },
    ],
  },
  // A wireless bridge between two sites. No numbered ports: the radio link to the other end and the cable to
  // the local network both start from the handle, so neither takes the place of the other.
  radiolink: {
    group: 'network',
    label: t('Ponte radio'),
    newName: t('Nuovo ponte radio'),
    fields: [
      { k: 'model', label: t('Modello'), ph: t('es. Ubiquiti LiteBeam 5AC, MikroTik LHG 60') },
      { k: 'mode', label: t('Modalità'), options: opts(['', 'Punto-punto', 'Punto-multipunto']) },
      { k: 'role', label: t('Ruolo'), options: opts(['', 'Master', 'Slave']) },
      { k: 'freq', label: t('Frequenza'), ph: t('es. 5 GHz, 5745 MHz, 60 GHz') },
      { k: 'speed', label: t('Capacità'), ph: t('es. 450 Mb/s') },
      { k: 'dist', label: t('Distanza'), ph: t('es. 2,3 km') },
      { k: 'ip', label: t('IP di gestione'), ph: t('es. 192.168.1.40') },
      { k: 'poe', label: t('Alimentazione PoE'), options: opts(YESNO) },
      { k: 'where', label: t('Posizione'), ph: t('es. Tetto del municipio, palo') },
    ],
  },
});

Object.assign(TYPES, {
  internet: {
    group: 'network',
    label: t('Internet / provider'),
    newName: t('Internet'),
    fields: [
      { k: 'provider', label: t('Provider'), ph: t('es. Dimensione, TIM, Fastweb') },
      {
        k: 'line',
        label: t('Tipo di linea'),
        options: opts(['', 'FTTH', 'FTTC', 'ADSL', 'Ponte radio', 'Fibra dedicata', 'Mobile 4G/5G']),
      },
      { k: 'speed', label: t('Banda'), ph: t('es. 1 Gb/s simmetrica') },
      { k: 'ip', label: t('IP pubblico'), ph: t('es. 203.0.113.10') },
      { k: 'contract', label: t('Contratto / assistenza'), ph: t('es. n. contratto, numero verde') },
    ],
  },
  router: {
    group: 'network',
    label: t('Router'),
    newName: t('Nuovo router'),
    ports: { min: 1, max: 48, default: 4, label: t('Porte') },
    fields: [
      { k: 'model', label: t('Modello'), ph: t('es. MikroTik RB4011') },
      { k: 'sw', label: t('Software'), ph: t('es. RouterOS') },
      { k: 'ip', label: t('IP di gestione'), ph: t('es. 192.168.1.254') },
      { k: 'where', label: t('Posizione'), ph: t('es. CED') },
    ],
  },
  server: {
    group: 'network',
    label: t('Server'),
    newName: t('Nuovo server'),
    ports: { min: 1, max: 8, default: 2, label: t('Schede di rete') },
    fields: [
      { k: 'role', label: t('Ruolo'), ph: t('es. Domain controller, file server') },
      { k: 'os', label: t('Sistema operativo'), ph: t('es. Windows Server 2022, Debian 12') },
      { k: 'ip', label: t('Indirizzo IP'), ph: t('es. 192.168.10.5') },
      { k: 'vlan', label: t('VLAN'), ph: t('es. 10') },
      { k: 'model', label: t('Modello / host'), ph: t('es. Dell R650, VM su Proxmox') },
      { k: 'where', label: t('Posizione'), ph: t('es. Rack 1, U12') },
    ],
  },
  patchpanel: {
    group: 'network',
    label: t('Patch panel'),
    newName: t('Nuovo patch panel'),
    ports: { min: 1, max: 96, default: 24, label: t('Porte') },
    fields: [
      {
        k: 'cable',
        label: t('Cablaggio'),
        options: opts(['', 'Cat5e', 'Cat6', 'Cat6A', 'Fibra OM3/OM4', 'Fibra OS2']),
      },
      { k: 'where', label: t('Posizione'), ph: t('es. Armadio piano terra') },
      { k: 'ref', label: t('Rif. etichetta'), ph: t('es. PP-A') },
    ],
  },
  phone: {
    group: 'network',
    label: t('Telefono IP'),
    newName: t('Nuovo telefono IP'),
    fields: [
      { k: 'ext', label: t('Interno'), ph: t('es. 214') },
      { k: 'model', label: t('Modello'), ph: t('es. Yealink T54W') },
      { k: 'ip', label: t('Indirizzo IP'), ph: t('es. 192.168.30.14') },
      { k: 'mac', label: t('MAC'), ph: t('es. 00:15:65:AA:BB:CC') },
      { k: 'vlan', label: t('VLAN'), ph: t('es. 30 (voce)') },
      { k: 'where', label: t('Posizione'), ph: t('es. Ufficio tributi') },
    ],
  },
});

// What runs on a server: drawn on their own, or embedded in the server (or VM, container) that hosts them
// (geometry.js, "hosting"). Embedded, they are rows inside the host and keep all their fields.
Object.assign(TYPES, {
  vm: {
    group: 'network',
    label: t('Macchina virtuale'),
    newName: t('Nuova macchina virtuale'),
    fields: [
      { k: 'role', label: t('Ruolo'), ph: t('es. Domain controller, file server') },
      { k: 'os', label: t('Sistema operativo'), ph: t('es. Windows Server 2022, Debian 12') },
      { k: 'ip', label: t('Indirizzo IP'), ph: t('es. 192.168.10.60') },
      { k: 'mac', label: t('MAC'), ph: t('es. 00:1A:2B:3C:4D:5E') },
      { k: 'vlan', label: t('VLAN'), ph: t('es. 10') },
      { k: 'cpu', label: t('vCPU'), ph: t('es. 4') },
      { k: 'ram', label: t('RAM'), ph: t('es. 16 GB') },
      { k: 'disk', label: t('Disco'), ph: t('es. 200 GB') },
      {
        k: 'platform',
        label: t('Piattaforma'),
        options: opts(['', 'Proxmox VE', 'VMware ESXi', 'Hyper-V', 'KVM', 'Xen', 'Cloud', 'Altro']),
      },
    ],
  },
  container: {
    group: 'network',
    label: t('Container'),
    newName: t('Nuovo container'),
    fields: [
      { k: 'image', label: t('Immagine'), ph: t('es. nginx:1.27, postgres:16') },
      { k: 'runtime', label: t('Ambiente'), options: opts(['', 'Docker', 'Podman', 'LXC', 'Kubernetes', 'Altro']) },
      { k: 'ip', label: t('Indirizzo IP'), ph: t('es. 172.17.0.5') },
      { k: 'ports', label: t('Porte pubblicate'), ph: t('es. 8080:80, 8443:443') },
      { k: 'role', label: t('Ruolo'), ph: t('es. reverse proxy, database') },
    ],
  },
  service: {
    group: 'network',
    label: t('Servizio'),
    newName: t('Nuovo servizio'),
    fields: [
      { k: 'sw', label: t('Software'), ph: t('es. PostgreSQL 16, nginx, IIS') },
      { k: 'port', label: t('Porta'), ph: t('es. 5432') },
      { k: 'proto', label: t('Protocollo'), options: opts(['TCP', 'UDP']) },
      { k: 'url', label: t('Indirizzo web'), ph: t('es. https://intranet.example.local') },
    ],
  },
});

// A sub-project is a node that stands for another whole board. It exists on both kinds of board.
Object.assign(TYPES, {
  subproject: {
    group: 'both',
    label: t('Sotto-progetto'),
    newName: t('Nuovo sotto-progetto'),
    ports: { min: 1, max: 48, default: 4, label: t('Porte di collegamento') },
    fields: [
      { k: 'desc', label: t('Descrizione'), ph: t('es. Rete della sede centrale') },
      { k: 'where', label: t('Sede'), ph: t('es. Municipio, CED') },
    ],
  },
});

// A port of the sub-project node one level up, shown inside the sub-project as the point where its devices
// are attached. Never offered in the palette: the parent board creates and removes it (boards/mirror.py).
Object.assign(TYPES, {
  uplink: {
    group: 'managed',
    label: t('Porta di ingresso'),
    newName: t('Porta di ingresso'),
    fields: [],
  },
});

export const TYPE_KEYS = Object.keys(TYPES);

/**
 * Nodes kept by the parent board inside a sub-project: its ports (`uplink`) and the copies of the nodes it
 * links to them (`mirror`). They can be moved and linked, not deleted or copied.
 */
/** @type {(node: { type: string, mirror?: object } | null | undefined) => boolean} */
export const isManaged = (node) => !!node && (node.type === 'uplink' || !!node.mirror);

/**
 * Kinds of board: which node types the palette offers and what the board is called.
 * @type {Record<string, { label: string, defaultName: string, calendar: boolean }>}
 */
export const KINDS = {
  backup: { label: t('Schema dei backup'), defaultName: t('Schema dei backup'), calendar: true },
  network: { label: t('Schema di rete'), defaultName: t('Schema di rete'), calendar: false },
};

/** @type {(kind: string) => string[]} */
export const typesOfKind = (kind) =>
  TYPE_KEYS.filter((k) => TYPES[k].group === 'both' || TYPES[k].group === (KINDS[kind] ? kind : 'backup'));

/** Network nodes are linked without a direction (no arrow). @type {(type: string) => boolean} */
export const isNetworkType = (type) => !!TYPES[type] && TYPES[type].group === 'network';

/** Nodes whose live status can be checked: network devices that have an IP address field (not the public one). */
/** @type {(type: string) => boolean} */
export const isMonitorable = (type) =>
  isNetworkType(type) && type !== 'internet' && TYPES[type].fields.some((f) => f.k === 'ip');
