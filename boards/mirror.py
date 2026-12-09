"""
What a board and its sub-project share, kept equal on both sides.

On the parent board a sub-project node S has ports. A port is *exposed* when it is ticked in S
(`exposed: [port, ...]`) or when a link of the parent uses it. Inside the child board:

- each exposed port k is an `uplink` node (`{"type": "uplink", "uplink": k}`): the point where the
  child's devices are attached to what is outside. Its name is the name of the port in the parent;
- each node X linked to S in the parent has a copy (`{"mirror": {"node": X}}`), linked to the uplink
  of the port it uses (an `auto` link).

The parent decides which of these nodes exist; their content is shared both ways. Saving the parent
copies X into its copies and the port names into the uplinks; saving the child copies the copies back
into X and the uplink names into the port names. Position and the child's own links stay per board.
A board is only changed by someone who can edit it; the others see it updated the next time it opens.
"""

import copy
import logging
import secrets
from functools import cache

from django.utils.translation import gettext as _

from .models import SUBPROJECT, Board, BoardLink, RevisionConflict

log = logging.getLogger(__name__)

UPLINK = "uplink"
# What a copy shares with its original. Not shared: position, colour, monitoring, links to other boards.
SYNC_KEYS = ("name", "fields", "notes", "custom", "ports", "portLabels", "schedules")
MAX_LABEL = 24  # same as the port names in web/js/model.js
GAP = 24


# ---------------------------------------------------------------- reading the drawing

def _nodes(data) -> list[dict]:
    raw = (data or {}).get("nodes") if isinstance(data, dict) else None
    return [n for n in raw or [] if isinstance(n, dict) and isinstance(n.get("id"), str)]


def _edges(data) -> list[dict]:
    raw = (data or {}).get("edges") if isinstance(data, dict) else None
    return [e for e in raw or [] if isinstance(e, dict)]


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


@cache
def _port_specs() -> dict:
    """(min, max, default) ports of each node type that has ports: the importer's table plus the sub-project."""
    from .bulk_import import TYPES  # imported here: bulk_import imports the API, which imports this module

    return {tid: spec[3] for tid, spec in TYPES.items() if spec[3]} | {SUBPROJECT: (1, 48, 4)}


def port_count(node) -> int:
    """Same as portCount() in web/js/geometry.js."""
    spec = _port_specs().get(node.get("type"))
    if not spec:
        return 0
    try:
        count = round(float(node.get("ports")))
    except (TypeError, ValueError, OverflowError):
        count = spec[2]
    return min(spec[1], max(spec[0], count))


def _port(value, count):
    value = _int(value)
    return value if value is not None and 1 <= value <= count else None


def _labels(node) -> list[str]:
    raw = node.get("portLabels")
    raw = raw if isinstance(raw, list) else []
    return [str(raw[i] or "")[:MAX_LABEL] if i < len(raw) else "" for i in range(port_count(node))]


def is_managed(node) -> bool:
    return node.get("type") == UPLINK or isinstance(node.get("mirror"), dict)


def _parent_side(parent_data, sub_id):
    """
    (sub-project node, links, peers) as seen in the parent, or None when the node is gone.
    links: [(peer id, peer is the "from" end, port of S, port of the peer, label)]; peers: {id: node}.
    """
    nodes = {n["id"]: n for n in _nodes(parent_data)}
    sub = nodes.get(sub_id)
    if not sub or sub.get("type") != SUBPROJECT:
        return None
    count = port_count(sub)
    links, peers = [], {}
    for edge in _edges(parent_data):
        start, end = edge.get("from"), edge.get("to")
        if start == end:
            continue
        if start == sub_id:
            peer_id, peer_is_from, sub_port, peer_port = end, False, edge.get("fp"), edge.get("tp")
        elif end == sub_id:
            peer_id, peer_is_from, sub_port, peer_port = start, True, edge.get("tp"), edge.get("fp")
        else:
            continue
        peer = nodes.get(peer_id)
        if not peer or peer.get("type") == UPLINK:  # a port of a higher level is not a device to copy
            continue
        peers[peer_id] = peer
        links.append((peer_id, peer_is_from, _port(sub_port, count), _port(peer_port, port_count(peer)), str(edge.get("label") or "")))
    return sub, links, peers


def exposed_ports(sub, links) -> set[int]:
    """Ports of the sub-project node that appear inside the child: the ticked ones and the ones in use."""
    count = port_count(sub)
    ticked = sub.get("exposed") if isinstance(sub.get("exposed"), list) else []
    return {p for p in (_port(v, count) for v in ticked) if p} | {sub_port for _p, _f, sub_port, _pp, _l in links if sub_port}


# ---------------------------------------------------------------- placing new nodes

class _Placer:
    """Free spots for new nodes: two columns on the left of what the child board already has."""

    def __init__(self, nodes):
        self.taken = [self._box(n) for n in nodes]
        own = [n for n in nodes if not is_managed(n)]
        self.left = min((_num(n.get("x")) for n in own), default=640)
        self.top = min((_num(n.get("y")) for n in own), default=0)

    @staticmethod
    def _box(node):
        width, height = _size(node)
        return _num(node.get("x")), _num(node.get("y")), width, height

    def place(self, node, column):
        width, height = _size(node)
        x = _snap(self.left - 320 * (column + 1))
        y = _snap(self.top)
        for _ in range(4000):
            if not any(x < bx + bw + GAP and bx < x + width + GAP and y < by + bh + GAP and by < y + height + GAP
                       for bx, by, bw, bh in self.taken):
                break
            y += 16
        node["x"], node["y"] = x, y
        self.taken.append((x, y, width, height))


def _num(value) -> float:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _snap(value) -> int:
    return round(value / 8) * 8


def _size(node):
    from .bulk_import import node_size

    if node.get("type") in _port_specs():
        if node.get("type") == SUBPROJECT:  # not in the importer's table, same geometry
            return node_size("router", min(48, port_count(node)))
        return node_size(node["type"], port_count(node))
    return node_size("client", 0)


def _new_id(prefix: str) -> str:
    return prefix + secrets.token_hex(6)


# ---------------------------------------------------------------- parent → child, child → parent

def to_child(parent_data, sub_id, child_data):
    """The child's data with uplinks and copies as the parent says; None when nothing changes."""
    side = _parent_side(parent_data, sub_id)
    if side is None:
        return strip(child_data)
    sub, links, peers = side
    exposed = exposed_ports(sub, links)
    labels = _labels(sub)

    data = copy.deepcopy(child_data) if isinstance(child_data, dict) else {}
    nodes = _nodes(data)
    uplinks, copies, drop = {}, {}, set()
    for node in nodes:
        if node.get("type") == UPLINK:
            port = _int(node.get("uplink"))
            if port in exposed and port not in uplinks:
                uplinks[port] = node
            else:
                drop.add(node["id"])
        elif isinstance(node.get("mirror"), dict):
            original = node["mirror"].get("node")
            if original in peers and original not in copies:
                copies[original] = node
            else:
                drop.add(node["id"])
    nodes = [n for n in nodes if n["id"] not in drop]
    edges = [e for e in _edges(data) if e.get("from") not in drop and e.get("to") not in drop]

    placer = _Placer(nodes)
    for port in sorted(exposed):
        node = uplinks.get(port)
        if node is None:
            node = {"id": _new_id("u"), "type": UPLINK, "uplink": port, "fields": {}, "notes": "", "custom": []}
            placer.place(node, 0)
            nodes.append(node)
            uplinks[port] = node
        node["name"] = labels[port - 1]
    for original_id, original in peers.items():
        node = copies.get(original_id)
        if node is None:
            node = {"id": _new_id("m"), "mirror": {"node": original_id}}
            copies[original_id] = node
            nodes.append(node)
            node.update(_shared(original), type=original.get("type"))
            placer.place(node, 1)
        else:
            _replace_shared(node, original)
            node["type"] = original.get("type")

    # the links between copies and uplinks, as in the parent (same direction, same port of the copy)
    wanted = {}
    for peer_id, peer_is_from, sub_port, peer_port, label in links:
        if not sub_port:
            continue
        copy_id, uplink_id = copies[peer_id]["id"], uplinks[sub_port]["id"]
        key = (copy_id, uplink_id, peer_port, None) if peer_is_from else (uplink_id, copy_id, None, peer_port)
        wanted.setdefault(key, label)
    kept, seen = [], set()
    for edge in edges:
        if edge.get("auto"):
            key = (edge.get("from"), edge.get("to"), edge.get("fp") or None, edge.get("tp") or None)
            if key not in wanted or key in seen:
                continue
            seen.add(key)
            edge["label"] = wanted[key]
        kept.append(edge)
    for key, label in wanted.items():
        if key not in seen:
            start, end, fp, tp = key
            kept.append({"id": _new_id("e"), "from": start, "to": end, "fp": fp, "tp": tp,
                         "label": label, "note": "", "vlans": [], "auto": True})

    if nodes == _nodes(child_data) and kept == _edges(child_data):
        return None
    data["nodes"], data["edges"] = nodes, kept
    return data


def to_parent(child_data, parent_data, sub_id):
    """The parent's data with the content of the child's copies and the names of its uplinks; None if unchanged."""
    data = copy.deepcopy(parent_data) if isinstance(parent_data, dict) else {}
    side = _parent_side(data, sub_id)
    if side is None:
        return None
    sub, _links, peers = side
    for node in _nodes(child_data):
        original = peers.get(node["mirror"].get("node")) if isinstance(node.get("mirror"), dict) else None
        if original is not None and original.get("type") == node.get("type"):
            _replace_shared(original, node)
    labels = _labels(sub)
    for node in _nodes(child_data):
        port = _port(node.get("uplink"), len(labels)) if node.get("type") == UPLINK else None
        if port:
            labels[port - 1] = str(node.get("name") or "")[:MAX_LABEL]
    if labels != _labels(sub) or (labels and not isinstance(sub.get("portLabels"), list)):
        sub["portLabels"] = labels
    return None if data == parent_data else data


def strip(child_data):
    """The data without uplinks, copies and their links (the board is no longer a sub-project); None if unchanged."""
    if not isinstance(child_data, dict):
        return None
    managed = {n["id"] for n in _nodes(child_data) if is_managed(n)}
    edges = [e for e in _edges(child_data)
             if not e.get("auto") and e.get("from") not in managed and e.get("to") not in managed]
    if not managed and len(edges) == len(child_data.get("edges") or []):
        return None
    data = dict(child_data)
    data["nodes"] = [n for n in child_data.get("nodes") or [] if not (isinstance(n, dict) and n.get("id") in managed)]
    data["edges"] = edges
    return data


def _shared(node) -> dict:
    return {key: copy.deepcopy(node[key]) for key in SYNC_KEYS if key in node}


def _replace_shared(target, source):
    for key in SYNC_KEYS:
        if key in source:
            target[key] = copy.deepcopy(source[key])
        else:
            target.pop(key, None)


# ---------------------------------------------------------------- what the parent shows about the child

def inside_ports(child_data) -> dict[int, list[dict]]:
    """For each uplink of the child: what the child links to it ({name, type, port}), its own links only."""
    nodes = {n["id"]: n for n in _nodes(child_data)}
    out = {}
    for edge in _edges(child_data):
        if edge.get("auto"):
            continue
        for here, there, there_port in (("from", "to", "tp"), ("to", "from", "fp")):
            uplink = nodes.get(edge.get(here))
            other = nodes.get(edge.get(there))
            port = _int(uplink.get("uplink")) if uplink and uplink.get("type") == UPLINK else None
            if port and other and other is not uplink:
                out.setdefault(port, []).append({
                    "name": str(other.get("name") or ""), "type": str(other.get("type") or ""),
                    "port": _port(edge.get(there_port), port_count(other)),
                })
    return out


# ---------------------------------------------------------------- saving the other boards

def _can_edit(board, user) -> bool:
    return Board.can_edit(board.role_for(user))


def _update(board, compute, user, label):
    """Recompute from the current content and save; retried if someone saved in between. The new data or None."""
    for _attempt in range(3):
        board.refresh_from_db()
        data = compute(board.data)
        if data is None:
            return None
        try:
            board.save_content(data, board.rev, author=user, label=label[:100])
            return data
        except RevisionConflict:
            continue
    return None


def propagate(board, user, visited=None):
    """After `board` was saved: bring its sub-projects and its parent up to date, then theirs, level by level."""
    visited = visited if visited is not None else set()
    visited.add(board.pk)
    data = board.data
    label = _("Aggiornato da «{name}»").format(name=board.name)
    # one query for all the children; only those that would change are read again and saved
    for child in Board.objects.with_role(user).filter(parent_link__parent=board).select_related("parent_link"):
        node_id = child.parent_link.node_id
        if child.pk in visited or to_child(data, node_id, child.data) is None or not _can_edit(child, user):
            continue
        if _update(child, lambda current, node_id=node_id: to_child(data, node_id, current), user, label) is not None:
            propagate(child, user, visited)
    link = BoardLink.objects.select_related("parent").filter(child=board).first()
    if link and link.parent_id not in visited and _can_edit(link.parent, user):
        parent = link.parent
        if _update(parent, lambda current: to_parent(data, current, link.node_id), user, label) is not None:
            propagate(parent, user, visited)


def after_save(board, user, previous_children, *, restored=False):
    """
    Called after the editor saved `board`. Boards that were sub-projects of it until now lose their
    uplinks and copies; the others are brought up to date. Errors are logged: the save itself succeeded.

    `restored`: the content is an old version. Its copies are old too: they are taken from the parent again
    instead of being sent to it, so restoring a sub-project never undoes changes made in the parent.
    """
    try:
        current = set(BoardLink.objects.filter(parent=board).values_list("child_id", flat=True))
        label = _("Non più sotto-progetto di «{name}»").format(name=board.name)
        for child in Board.objects.filter(pk__in=set(previous_children) - current):
            if _can_edit(child, user):
                _update(child, strip, user, label)
        if restored:
            _update(board, _from_parent(board), user, _("Aggiornato dal progetto padre"))
        propagate(board, user)
    except Exception:  # noqa: BLE001 - the other boards are fixed the next time they open
        log.exception("sub-project sync failed after saving board %s", board.public_id)


def _from_parent(board):
    """How to recompute `board` from its parent (or clean it up when it has none)."""
    link = BoardLink.objects.select_related("parent").filter(child=board).first()
    if not link:
        return strip
    return lambda current: to_child(link.parent.data, link.node_id, current)


def refresh(board, user):
    """
    The board's data, brought up to date with its parent when it opens (or cleaned up when it no longer has
    one). Saved only if the user can edit it; otherwise just shown that way.
    """
    link = BoardLink.objects.select_related("parent").filter(child=board).first()
    compute = _from_parent(board)
    label = _("Aggiornato da «{name}»").format(name=link.parent.name) if link else _("Non è più un sotto-progetto")
    data = compute(board.data)
    if data is None:
        return board.data
    if not _can_edit(board, user):
        return data
    try:
        if _update(board, compute, user, label) is not None:
            propagate(board, user)
    except Exception:  # noqa: BLE001
        log.exception("sub-project refresh failed for board %s", board.public_id)
        return data
    return board.data
