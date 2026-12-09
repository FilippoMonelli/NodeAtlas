// The single source of truth for the board being edited.
//
// All changes go through the Store so every part of the UI can react to them.
// It has no DOM code, which keeps it easy to test.
//
// Events (subscribe with store.on(name, handler)):
//   restore  the whole board was replaced (load, import, undo/redo)   { fit }
//   nodes    nodes were added or removed
//   node     one node changed                                         { id }
//   move     one node was dragged                                     { id }
//   nodes-moved  several nodes were moved (group drag, zone, align)   { ids }
//   zones    zones were added, removed, moved or resized
//   edges    links were added, removed or edited
//   meta     the board name changed
//   select   the selection changed                                    selection | null
//   status   live status of the monitored nodes changed (not saved)   —
//   commit   a change worth saving was made (history + autosave)      { key }
//
// The operations live in store/, one module per subject; each adds its methods to the class below.

import { StoreBase } from './store/base.js';
import { History } from './store/history.js';
import { Selection } from './store/selection.js';
import { Nodes } from './store/nodes.js';
import { Arrange } from './store/arrange.js';
import { Clipboard } from './store/clipboard.js';
import { Edges } from './store/edges.js';
import { Zones } from './store/zones.js';
import { Hosting } from './store/hosting.js';
import { Subprojects } from './store/subprojects.js';
import { Monitoring } from './store/monitoring.js';

// Each mixin wraps the class before it (written inside out, so the type checker sees every method).
export class Store extends Monitoring(
  Subprojects(Hosting(Zones(Edges(Clipboard(Arrange(Nodes(Selection(History(StoreBase))))))))),
) {}
