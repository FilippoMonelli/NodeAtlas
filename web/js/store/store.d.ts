// The Store is put together from mixins (see ../store.js), and a mixin may call a method that another one adds.
// These declarations tell the type checker (npm run typecheck) about those methods; nothing here runs.
import type { Selection } from '../types.js';

declare module './base.js' {
  interface StoreBase {
    // history.js
    commit(key?: string | null): void;
    _resetHistory(): void;
    // selection.js
    select(selection: Selection | null): void;
    selectMany(ids: string[]): void;
    readonly selectedNodeIds: string[];
    _clearStaleSelection(): void;
    // nodes.js
    editNode(id: string, mutate: (node: import('../types.js').BoardNode) => void, key?: string | null): void;
    // zones.js
    zone(id: string): import('../types.js').Zone | null;
  }
}
