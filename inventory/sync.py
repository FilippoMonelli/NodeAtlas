"""
Board drawing <-> inventory.

Every save of a network board updates the assets and relations of that board (`sync_board`, connected to the
`board_saved` signal): the drawing stays what it was, the inventory follows it. The other way round, a change
made in the inventory to something the drawing also holds (name, IP, MAC, site, notes, check) is written into
the drawing as a new revision (`write_to_board`), so the board shows it the next time it is opened.

The pure functions (`assets_from_board`, `relations_from_board`) are also used by the data migration that
filled the inventory from the boards already drawn.
"""

import ipaddress
import re

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

# What the drawing holds for each network node type (the inspector fields in web/js/config.js).
TYPE_FIELDS = {
    "client": {"ip", "mac", "where"},
    "switch": {"ip", "where"},
    "firewall": {"ip", "where"},
    "ap": {"ip", "where"},
    "radiolink": {"ip", "where"},
    "internet": {"ip"},
    "router": {"ip", "where"},
    "server": {"ip", "where"},
    "patchpanel": {"where"},
    "phone": {"ip", "mac", "where"},
    # what runs on a server: drawn free or embedded in its host (`host` = the host's node id)
    "vm": {"ip", "mac"},
    "container": {"ip"},
    "service": {"port"},
}
# What each type can host (same rules as web/js/geometry.js). An embedded server is a virtual one: hosts like a VM.
HOSTS = {"server": {"vm", "container", "service", "server"}, "vm": {"container", "service"}, "container": {"service"}}
NETWORK_TYPES = set(TYPE_FIELDS)
MONITOR_METHODS = ("ping", "tcp", "http", "https")
MAC_RE = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
VM_HINT = re.compile(r"\b(vm|virtual|virtuale|hyper-?v|esxi guest|kvm guest)\b", re.I)


# ---------------------------------------------------------------- reading the drawing

def clean_ip(value) -> str:
    try:
        return str(ipaddress.ip_address(str(value or "").strip()))
    except ValueError:
        return ""


def clean_mac(value) -> str:
    mac = str(value or "").strip().upper().replace("-", ":")
    return mac if MAC_RE.match(mac) else ""


def clean_monitor(raw) -> dict:
    """Same rules as normalizeMonitor() in web/js/model.js."""
    if not isinstance(raw, dict) or raw.get("method") not in MONITOR_METHODS:
        return {}
    out = {"method": raw["method"]}
    port = raw.get("port")
    if raw["method"] != "ping" and isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535:
        out["port"] = port
    if raw["method"] in ("http", "https") and isinstance(raw.get("path"), str) and raw["path"].startswith("/"):
        out["path"] = raw["path"][:200]
    return out


def kind_for(node: dict) -> str:
    """The inventory kind of a drawn node."""
    fields = node.get("fields") if isinstance(node.get("fields"), dict) else {}
    node_type = node.get("type")
    if node_type == "server":
        if node.get("host"):
            return "vm"  # a server embedded in another one is a virtual server
        return "vm" if VM_HINT.search(str(fields.get("model") or "")) else "physical_server"
    if node_type in ("vm", "container", "service"):
        return node_type
    if node_type == "client":
        return "physical_server" if fields.get("ctype") == "Server" else "client"
    return {
        "switch": "switch", "router": "router", "firewall": "firewall", "ap": "access_point",
        "radiolink": "access_point", "phone": "client",
    }.get(node_type, "other")


def eligible_nodes(data) -> list[dict]:
    """The nodes that are real devices: network types, not the copies kept by a parent board."""
    raw = data.get("nodes") if isinstance(data, dict) else None
    return [
        n for n in raw or []
        if isinstance(n, dict) and isinstance(n.get("id"), str) and n["id"] and len(n["id"]) <= 64
        and n.get("type") in NETWORK_TYPES and not n.get("mirror")
    ]


def node_values(node: dict) -> dict:
    """What the drawing says about one asset (only the keys the drawing holds for that node type)."""
    fields = node.get("fields") if isinstance(node.get("fields"), dict) else {}
    held = TYPE_FIELDS.get(node.get("type"), set())
    out = {
        "node_type": node.get("type"),
        "name": str(node.get("name") or "").strip()[:200],
        "notes": str(node.get("notes") or ""),
        "monitor": clean_monitor(node.get("monitor")) if "ip" in held and node.get("type") != "internet" else {},
        "pos_x": float(node["x"]) if isinstance(node.get("x"), (int, float)) else None,
        "pos_y": float(node["y"]) if isinstance(node.get("y"), (int, float)) else None,
    }
    if "ip" in held:
        ip = clean_ip(fields.get("ip"))
        out["ip_addresses"] = [ip] if ip else []
    if "mac" in held:
        out["mac"] = clean_mac(fields.get("mac"))
    if "where" in held:
        out["site"] = str(fields.get("where") or "").strip()[:200]
    if node.get("type") == "service":
        port = str(fields.get("port") or "").strip()
        out["port"] = int(port) if port.isdigit() and 1 <= int(port) <= 65535 else None
        out["protocol"] = "udp" if str(fields.get("proto") or "").strip().lower() == "udp" else "tcp"
    return out


def hosts_of(nodes) -> dict:
    """{node id: host node id} for the valid embeddings: the host exists, accepts that type, no loops."""
    by_id = {n["id"]: n for n in nodes}
    out = {}
    for node in nodes:
        host = by_id.get(node.get("host")) if isinstance(node.get("host"), str) else None
        if not host or host["id"] == node["id"]:
            continue
        host_type = "vm" if host.get("type") == "server" and host.get("host") else host.get("type")
        if node.get("type") in HOSTS.get(host_type, set()):
            out[node["id"]] = host["id"]
    for node_id in list(out):  # cut loops
        seen, cur = {node_id}, out.get(node_id)
        while cur in out:
            if cur in seen:
                out.pop(node_id, None)
                break
            seen.add(cur)
            cur = out[cur]
    return out


def assets_from_board(data) -> list[dict]:
    """[{node_id, kind, host, ...node_values}] for every eligible node (`host`: node id of its host, or None)."""
    nodes = eligible_nodes(data)
    hosts = hosts_of(nodes)
    out = []
    for node in nodes:
        node = {**node, "host": hosts.get(node["id"])}  # an invalid host is ignored, as the editor does
        out.append({"node_id": node["id"], "kind": kind_for(node), "host": node["host"], **node_values(node)})
    # a guest has no site of its own: its host's
    by_node = {a["node_id"]: a for a in out}
    for asset in out:
        top, seen = asset, set()
        while top["host"] and top["host"] in by_node and top["node_id"] not in seen:
            seen.add(top["node_id"])
            top = by_node[top["host"]]
        if top is not asset and not asset.get("site") and top.get("site"):
            asset["site"] = top["site"]
    return out


def relations_from_board(data) -> list[dict]:
    """[{edge_id, source (node id), target (node id), label}] for the links between two different devices."""
    ids = {n["id"] for n in eligible_nodes(data)}
    out, seen = [], set()
    for edge in (data.get("edges") if isinstance(data, dict) else None) or []:
        if not isinstance(edge, dict):
            continue
        edge_id, source, target = edge.get("id"), edge.get("from"), edge.get("to")
        if not isinstance(edge_id, str) or not edge_id or len(edge_id) > 64 or edge_id in seen:
            continue
        if source in ids and target in ids and source != target:
            seen.add(edge_id)
            out.append({"edge_id": edge_id, "source": source, "target": target, "label": str(edge.get("label") or "")[:200]})
    return out


# ---------------------------------------------------------------- drawing -> inventory

def _state_for_monitor(asset, monitor) -> str | None:
    """New state when the check is switched on or off (None: unchanged)."""
    if asset.node_type == "service":
        return None  # a service is checked on its port, without a check of its own
    if not monitor and asset.state != "unmonitored" and asset.kind != "service":
        return "unmonitored"
    if monitor and asset.state == "unmonitored":
        return "unknown"
    return None


def sync_board(board, data=None, *, origin="", user=None) -> dict:
    """
    Brings the board's assets and relations in line with its drawing. New nodes become assets (origin `origin`
    or "drawn"); removed nodes are marked removed (an undo brings them back with children and history).
    Returns counts {added, updated, removed}.
    """
    from .models import Asset, InventoryEvent

    if board.kind != "network":
        return {"added": 0, "updated": 0, "removed": 0}
    data = board.data if data is None else data
    now = timezone.now()
    wanted = assets_from_board(data)
    existing = {a.node_id: a for a in Asset.objects.filter(board=board).exclude(node_id="")}
    added, changed = [], []
    hosts = {}
    for values in wanted:
        values = dict(values)
        hosts[values["node_id"]] = values.pop("host")
        asset = existing.get(values["node_id"])
        if asset is None:
            asset = Asset(board=board, origin=origin or Asset.Origin.DRAWN, created_at=now)
            checked = values["monitor"] or (values.get("port") and values.get("protocol") == "tcp")
            asset.state = "unknown" if checked else "unmonitored"
            for key, value in values.items():
                setattr(asset, key, value)
            added.append(asset)
            continue
        dirty = False
        if values["node_type"] != asset.node_type:
            asset.kind = values["kind"]  # the type changed on the board: the inventory kind follows
        if asset.removed_at is not None:
            asset.removed_at, dirty = None, True
        new_state = _state_for_monitor(asset, values["monitor"])
        if new_state:
            asset.state, asset.changed_at, dirty = new_state, now, True
        for key, value in values.items():
            if key == "kind":
                continue  # set on creation; the inventory may correct it (e.g. a "server" that is a VM)
            if key == "mac" and not value:
                continue  # an empty MAC on the board means "not written", not "none": keep what the scans learned
            if getattr(asset, key) != value:
                setattr(asset, key, value)
                dirty = True
        if dirty:
            changed.append(asset)

    Asset.objects.bulk_create(added)
    fields = ["node_type", "name", "notes", "monitor", "pos_x", "pos_y", "ip_addresses", "mac", "site", "kind",
              "port", "protocol", "state", "changed_at", "removed_at", "updated_at"]
    for asset in changed:
        asset.updated_at = now
    Asset.objects.bulk_update(changed, fields, batch_size=500)
    present = {v["node_id"] for v in wanted}
    gone = [a for a in existing.values() if a.node_id not in present and a.removed_at is None]
    if gone:
        Asset.objects.filter(pk__in=[a.pk for a in gone]).update(removed_at=now)
    _sync_hosts(board, hosts, now)
    if added:
        _adopt_discoveries(board, added)
    author = user if getattr(user, "is_authenticated", False) else None
    InventoryEvent.objects.bulk_create(
        [InventoryEvent(board=board, asset=a, kind="added", user=author, created_at=now,
                        message=_("«{name}» aggiunto all'inventario").format(name=a.name or a.node_id)[:300]) for a in added]
        + [InventoryEvent(board=board, asset=a, kind="removed", user=author, created_at=now,
                          message=_("«{name}» tolto dalla lavagna").format(name=a.name or a.node_id)[:300]) for a in gone],
        batch_size=500,
    )

    _sync_relations(board, data)
    return {"added": len(added), "updated": len(changed), "removed": len(gone)}


def _sync_hosts(board, hosts, now):
    """A drawn asset's host is the drawing's: embedded in a server on the board means hosted by it here."""
    from .models import Asset

    by_node = dict(Asset.objects.filter(board=board).exclude(node_id="").values_list("node_id", "pk"))
    current = dict(Asset.objects.filter(board=board).exclude(node_id="").values_list("node_id", "parent_id"))
    for node_id, host in hosts.items():
        wanted = by_node.get(host) if host else None
        if node_id in by_node and current.get(node_id) != wanted:
            Asset.objects.filter(pk=by_node[node_id]).update(parent_id=wanted, updated_at=now)


def _adopt_discoveries(board, added):
    """New nodes that were added from the scan panel: their assets get what the scan found."""
    from .models import Asset, DiscoveredItem

    by_node = {a.node_id: a for a in added}
    items = DiscoveredItem.objects.filter(board=board, state=DiscoveredItem.State.APPROVED, node_id__in=list(by_node))
    for item in items:
        asset = by_node[item.node_id]
        asset.origin = Asset.Origin.DISCOVERED
        asset.hostname = asset.hostname or item.hostname
        asset.mac = asset.mac or item.mac
        asset.services = asset.services or item.services
        asset.save(update_fields=["origin", "hostname", "mac", "services", "updated_at"])
        item.asset = asset
        item.save(update_fields=["asset"])


def _sync_relations(board, data):
    from .models import Asset, Relation

    wanted = relations_from_board(data)
    by_node = dict(Asset.objects.filter(board=board).exclude(node_id="").values_list("node_id", "pk"))
    current = {r.edge_id: r for r in Relation.objects.filter(board=board).exclude(edge_id="")}
    keep, new, changed = set(), [], []
    for item in wanted:
        source, target = by_node.get(item["source"]), by_node.get(item["target"])
        if not source or not target:
            continue
        keep.add(item["edge_id"])
        relation = current.get(item["edge_id"])
        if relation is None:
            new.append(Relation(board=board, edge_id=item["edge_id"], source_id=source, target_id=target,
                                kind=Relation.Kind.CONNECTED_TO, label=item["label"]))
        elif (relation.source_id, relation.target_id, relation.label) != (source, target, item["label"]):
            relation.source_id, relation.target_id, relation.label = source, target, item["label"]
            changed.append(relation)
    Relation.objects.bulk_create(new)
    Relation.objects.bulk_update(changed, ["source", "target", "label"])
    stale = [pk for edge_id, r in current.items() if edge_id not in keep for pk in [r.pk]]
    if stale:
        Relation.objects.filter(pk__in=stale).delete()


def on_board_saved(sender, board, data, origin="", author=None, **kwargs):
    sync_board(board, data, origin=origin, user=author)


def on_board_model_saved(sender, instance, raw=False, update_fields=None, **kwargs):
    if raw or (update_fields is not None and not {"data", "kind"} & set(update_fields)):
        return
    sync_board(instance)


# ---------------------------------------------------------------- inventory -> drawing

# Asset attributes the drawing also holds, and where.
DRAWN_KEYS = ("name", "ip_addresses", "mac", "site", "notes", "monitor")


def drawing_changes(asset, changes: dict) -> dict:
    """The part of `changes` (asset attribute -> new value) that must also be written into the drawing."""
    held = TYPE_FIELDS.get(asset.node_type, set())
    out = {}
    for key, value in changes.items():
        if key in ("name", "notes", "monitor"):
            out[key] = value
        elif key == "ip_addresses" and "ip" in held:
            out[key] = value
        elif key == "mac" and "mac" in held:
            out[key] = value
        elif key == "site" and "where" in held:
            out[key] = value
        elif key in ("port", "protocol") and "port" in held:
            out[key] = value
        elif key == "parent":
            out[key] = value  # the host on the board (checked by the caller: a drawn asset of the same board)
    return out


def apply_to_node(node: dict, changes: dict) -> dict:
    """A copy of the drawn node with the inventory changes applied."""
    node = dict(node)
    fields = dict(node.get("fields") or {}) if isinstance(node.get("fields"), dict) else {}
    for key, value in changes.items():
        if key == "name":
            node["name"] = value
        elif key == "notes":
            node["notes"] = value
        elif key == "monitor":
            if value:
                node["monitor"] = value
            else:
                node.pop("monitor", None)
        elif key == "ip_addresses":
            fields["ip"] = value[0] if value else ""
        elif key == "mac":
            fields["mac"] = value
        elif key == "site":
            fields["where"] = value
        elif key == "port":
            fields["port"] = str(value) if value else ""
        elif key == "protocol":
            fields["proto"] = (value or "tcp").upper()
        elif key == "parent":
            if value is not None and getattr(value, "node_id", ""):
                node["host"] = value.node_id
            else:
                node.pop("host", None)
    node["fields"] = fields
    return node


def write_to_board(asset, changes: dict, user) -> bool:
    """
    Writes into the drawing what changed in the inventory (a new revision, recorded in the history). Returns
    whether the board changed. Open editors see "changed elsewhere" at their next save, as with any other edit.
    """
    from boards.models import Board

    changes = drawing_changes(asset, changes)
    if not asset.node_id or not changes:
        return False
    with transaction.atomic():
        board = Board.objects.select_for_update().get(pk=asset.board_id)
        data = dict(board.data) if isinstance(board.data, dict) else {}
        nodes = list(data.get("nodes") or [])
        for index, node in enumerate(nodes):
            if isinstance(node, dict) and node.get("id") == asset.node_id:
                nodes[index] = apply_to_node(node, changes)
                break
        else:
            return False
        data["nodes"] = nodes
        board.save_content(data, board.rev, author=user, label=_("Aggiornato dall'inventario")[:100])
    return True


def add_node_for(board, node: dict, user, *, origin: str) -> None:
    """Adds a node to the drawing (approving a discovered item from the dashboard)."""
    from boards.models import Board

    with transaction.atomic():
        current = Board.objects.select_for_update().get(pk=board.pk)
        data = dict(current.data) if isinstance(current.data, dict) else {}
        data["nodes"] = list(data.get("nodes") or []) + [node]
        current.save_content(data, current.rev, author=user, origin=origin,
                             label=_("Aggiunto dall'inventario")[:100])


def remove_node(asset, user) -> bool:
    """Removes the asset's node (and its links) from the drawing: a new revision. Its guests become free."""
    from boards.models import Board

    if not asset.node_id:
        return False
    with transaction.atomic():
        board = Board.objects.select_for_update().get(pk=asset.board_id)
        data = dict(board.data) if isinstance(board.data, dict) else {}
        nodes = [n for n in data.get("nodes") or [] if not (isinstance(n, dict) and n.get("id") == asset.node_id)]
        for node in nodes:
            if isinstance(node, dict) and node.get("host") == asset.node_id:
                node.pop("host", None)
        data["nodes"] = nodes
        data["edges"] = [e for e in data.get("edges") or []
                         if not (isinstance(e, dict) and asset.node_id in (e.get("from"), e.get("to")))]
        board.save_content(data, board.rev, author=user, label=_("Aggiornato dall'inventario")[:100])
    return True
