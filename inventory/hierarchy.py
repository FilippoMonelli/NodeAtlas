"""
Status along the hierarchy (physical server -> VMs and containers -> services). Pure functions, no database.

Each asset has its own state, from its last check: up, degraded, down, unknown (monitored, no answer yet) or
unmonitored (nobody checks it, grey). The state shown — the *effective* state — also depends on its relatives:

* downwards: a host that is down takes down what it hosts. A hosted asset with no check of its own (or no
  answer yet) is shown down "because of its host"; one whose own check still answers keeps its own state.
* upwards: a host that answers but has something down or degraded inside is shown degraded. A host nobody
  checks takes its colour from what it hosts: all up -> up, all down -> down, a mix -> degraded.
"""

UP, DEGRADED, DOWN, UNKNOWN, UNMONITORED = "up", "degraded", "down", "unknown", "unmonitored"
KNOWN = (UP, DEGRADED, DOWN)
SEVERITY = {UNMONITORED: 0, UNKNOWN: 1, UP: 2, DEGRADED: 3, DOWN: 4}


def combine(states) -> str | None:
    """The state of a group: None if no member has a known state."""
    known = [s for s in states if s in KNOWN]
    if not known:
        return None
    if all(s == UP for s in known):
        return UP
    if all(s == DOWN for s in known):
        return DOWN
    return DEGRADED


def effective_states(items) -> dict:
    """
    items: {id: {"state": own state, "parent": parent id or None}}. Returns
    {id: {"state": effective, "own": own, "reason": "" | "parent" | "children", "children": {state: count}}}.
    Parents outside `items` are ignored; a loop in the parents is cut where it closes.
    """
    children = {key: [] for key in items}
    parent_of = {}
    for key, item in items.items():
        parent = item.get("parent")
        if parent in items and parent != key:
            parent_of[key] = parent
    # cut loops: walk up from every node, drop the link that closes a cycle
    for key in list(parent_of):
        seen, node = {key}, key
        while node in parent_of:
            node = parent_of[node]
            if node in seen:
                parent_of.pop(key, None)
                break
            seen.add(node)
    for key, parent in parent_of.items():
        children[parent].append(key)

    result = {}

    # upwards first (post-order): a host's state with what it hosts
    def up_state(key, depth=0) -> str:
        if key in result:
            return result[key]["state"]
        own = items[key].get("state") or UNMONITORED
        kids = [up_state(child, depth + 1) for child in children[key]]
        counts = {}
        for state in kids:
            counts[state] = counts.get(state, 0) + 1
        state, reason = own, ""
        group = combine(kids)
        if own == UP and group in (DOWN, DEGRADED):
            state, reason = DEGRADED, "children"
        elif own in (UNMONITORED, UNKNOWN) and group is not None:
            state, reason = group, "children"
        result[key] = {"state": state, "own": own, "reason": reason, "children": counts}
        return state

    for key in items:
        up_state(key)

    # then downwards: what a host that is down takes with it
    def push_down(key, host_down: bool):
        entry = result[key]
        if host_down and entry["own"] in (UNMONITORED, UNKNOWN, DOWN):
            entry["state"], entry["reason"] = DOWN, entry["reason"] if entry["own"] == DOWN else "parent"
        down = entry["state"] == DOWN
        for child in children[key]:
            push_down(child, down)

    for key in items:
        if key not in parent_of:
            push_down(key, False)
    return result
