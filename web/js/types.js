// Shapes of the board data, for the type checker (npm run typecheck) and for the reader. Nothing runs here:
// other modules refer to these with `import('./types.js').Board` in their JSDoc comments.
// The source of truth for what a valid board holds is normalize() in model.js; keep the two in step.

/**
 * A board as it is saved (plain JSON).
 * @typedef {object} Board
 * @property {BoardKind} kind
 * @property {string} name
 * @property {string} updated ISO date of the last change
 * @property {BoardNode[]} nodes
 * @property {Edge[]} edges
 * @property {Vlan[]} vlans
 * @property {Zone[]} zones
 */

/** @typedef {'backup' | 'network'} BoardKind */

/**
 * A node of the board. `type` is a key of TYPES (config.js); the optional properties depend on it.
 * @typedef {object} BoardNode
 * @property {string} id
 * @property {string} type
 * @property {number} x
 * @property {number} y
 * @property {string} name
 * @property {number} ci colour index, 0-7
 * @property {Record<string, string>} fields values of the type's fields (TYPES[type].fields)
 * @property {string} notes
 * @property {{ k: string, v: string }[]} custom fields added by the user
 * @property {NodeRef} [ref] documentation page or board it points to
 * @property {Monitor} [monitor] live-status check (scan feature)
 * @property {string} [host] id of the node it is embedded in (a VM in its server)
 * @property {{ board: string }} [sub] sub-project node: the child board
 * @property {number[]} [exposed] sub-project node: ports shown inside the child board
 * @property {number} [uplink] inside a sub-project: port of the parent's node
 * @property {{ node: string }} [mirror] inside a sub-project: copy of one of the parent's nodes
 * @property {Schedule[]} [schedules] backup jobs
 * @property {number} [ports] types with ports: how many
 * @property {string[]} [portLabels] types with ports: one label per port
 */

/**
 * @typedef {object} NodeRef
 * @property {string} board
 * @property {string} node
 * @property {string} name
 */

/**
 * @typedef {object} Monitor
 * @property {'ping' | 'tcp' | 'http' | 'https'} method
 * @property {number} [port]
 * @property {string} [path]
 */

/**
 * When a backup job runs. `days` are 0 (Monday) to 6; `monthDay` is 1-31 or 'L' (last day).
 * @typedef {object} Schedule
 * @property {string} id
 * @property {string} label
 * @property {'daily' | 'weekly' | 'monthly'} freq
 * @property {string} time HH:MM
 * @property {number[]} days
 * @property {number | 'L'} monthDay
 * @property {number} dur minutes
 */

/**
 * A link between two nodes, or between two ports of the same patch panel. fp / tp: ports (1-based) or null.
 * @typedef {object} Edge
 * @property {string} id
 * @property {string} from
 * @property {string} to
 * @property {number | null} fp
 * @property {number | null} tp
 * @property {string} label
 * @property {string} note
 * @property {string[]} vlans ids of the board's VLANs
 * @property {boolean} [auto] inside a sub-project: kept by the parent board
 */

/**
 * @typedef {object} Vlan
 * @property {string} id
 * @property {string} name
 * @property {string} subnet
 * @property {string} color
 */

/**
 * A rectangle that groups nodes visually.
 * @typedef {object} Zone
 * @property {string} id
 * @property {string} name
 * @property {number} x
 * @property {number} y
 * @property {number} w
 * @property {number} h
 * @property {number} ci index into VLAN_COLORS
 */

/**
 * What is selected on the board.
 * @typedef {{ kind: 'node' | 'edge' | 'zone', id: string } | { kind: 'multi', ids: string[] }} Selection
 */

/**
 * Nodes and links copied to the clipboard (also shared between tabs: see keyboard.js).
 * @typedef {object} Clip
 * @property {string} app
 * @property {BoardKind} kind
 * @property {BoardNode[]} nodes
 * @property {Edge[]} edges
 */

/**
 * What the server says about the board a sub-project node points to.
 * @typedef {object} SubInfo
 * @property {'ok' | 'denied' | 'missing'} status
 * @property {string} [name]
 * @property {string} [kind]
 * @property {number} [nodes] how many
 * @property {number} [edges] how many
 * @property {boolean} [can_edit]
 * @property {Record<string, { name?: string, type?: string, port?: number | null }[]>} [ports] port of the
 *   sub-project node -> what the child board links to it inside
 */

/**
 * Live status of a monitored node (scan feature).
 * @typedef {object} LiveStatus
 * @property {'up' | 'down' | 'unknown'} state
 * @property {number | null} [latency_ms]
 * @property {string} [detail]
 * @property {string} [checked_at]
 * @property {string} [changed_at]
 */

export {};
