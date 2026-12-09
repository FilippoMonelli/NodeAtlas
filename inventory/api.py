"""
Inventory JSON API (session authentication, CSRF token for writes). Used by the editor's "Inventory" section
and by the dashboard. What a user sees and changes follows the boards: any role can read the assets of a board,
editing needs the edit role.
"""

import ipaddress
import re
from datetime import timedelta

from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from boards.api import api_login_required, error, read_json_body
from boards.models import Board
from config import features

from . import sync
from .events import record_event
from .hierarchy import effective_states
from .models import Asset, AssetStatus, DiscoveredItem, InventoryEvent, Relation, State

MAX_TAGS = 20
MAX_IPS = 8
TAG_RE = re.compile(r"^[\w .:/+#-]{1,40}$")


def iso(value):
    return value.isoformat() if value else None


# ---------------------------------------------------------------- access

def readable_boards(user):
    """Network boards the user can open, with the role annotated (role_for answers without a query)."""
    return Board.objects.visible_to(user).with_role(user).filter(kind=Board.Kind.NETWORK).select_related("owner")


def board_param(request, *, need=None, value=None):
    """(board, role, error). The board named by `value` or ?board=; 404 without access, 403 without the role needed."""
    public_id = value if value is not None else request.GET.get("board", "")
    board = Board.objects.filter(public_id=str(public_id)[:32]).first() if public_id else None
    role = board.role_for(request.user) if board else None
    if role is None:
        return None, None, error(404, "not_found", _("Lavagna non trovata."))
    if board.kind != Board.Kind.NETWORK:
        return None, None, error(409, "not_network", _("L'inventario è disponibile solo per gli schemi di rete."))
    if not Board.allows(role, need):
        return None, None, error(403, "forbidden", _("Hai accesso in sola lettura a questa lavagna."))
    return board, role, None


def asset_for(request, asset_id, *, need=None):
    """(asset, role, error)."""
    asset = Asset.objects.select_related("board", "parent").filter(pk=asset_id).first()
    role = asset.board.role_for(request.user) if asset else None
    if role is None:
        return None, None, error(404, "not_found", _("Asset non trovato."))
    if not Board.allows(role, need):
        return None, None, error(403, "forbidden", _("Hai accesso in sola lettura a questa lavagna."))
    return asset, role, None


# ---------------------------------------------------------------- states and JSON

def effective_for(board_ids) -> dict:
    """{asset pk: effective state entry} for the live assets of these boards (see inventory/hierarchy.py)."""
    rows = Asset.objects.filter(board_id__in=list(board_ids)).alive().values("pk", "state", "parent_id")
    return effective_states({r["pk"]: {"state": r["state"], "parent": r["parent_id"]} for r in rows})


def asset_json(asset, effective=None, *, role=None, board=None) -> dict:
    entry = (effective or {}).get(asset.pk) or {"state": asset.state, "own": asset.state, "reason": "", "children": {}}
    board = board or asset.board
    return {
        "id": asset.pk, "board": board.public_id, "board_name": board.name, "node_id": asset.node_id,
        "node_type": asset.node_type, "name": asset.name, "kind": asset.kind, "kind_label": asset.get_kind_display(),
        "parent": asset.parent_id, "ip_addresses": asset.ip_addresses, "mac": asset.mac, "hostname": asset.hostname,
        "site": asset.site, "responsible": asset.responsible, "notes": asset.notes, "tags": asset.tags,
        "origin": asset.origin, "pos": {"x": asset.pos_x, "y": asset.pos_y} if asset.pos_x is not None else None,
        "show_on_screen": asset.show_on_screen, "monitor": asset.monitor, "port": asset.port, "protocol": asset.protocol,
        "services": asset.services, "state": entry["state"], "own_state": entry["own"], "state_reason": entry["reason"],
        "children_states": entry["children"], "latency_ms": asset.latency_ms, "detail": asset.detail,
        "checked_at": iso(asset.checked_at), "changed_at": iso(asset.changed_at), "removed": asset.removed_at is not None,
        "metrics": asset.metrics, "created_at": iso(asset.created_at),
        **({"can_edit": Board.can_edit(role)} if role is not None else {}),
    }


def event_json(event) -> dict:
    return {
        "id": event.pk, "board": event.board.public_id, "board_name": event.board.name, "kind": event.kind,
        "asset": event.asset_id, "asset_name": event.asset.name if event.asset_id and event.asset else "",
        "item": event.item_id, "old_state": event.old_state, "new_state": event.new_state, "message": event.message,
        "created_at": iso(event.created_at), "user": event.user.get_username() if event.user_id and event.user else None,
    }


def relation_json(relation) -> dict:
    return {"id": relation.pk, "source": relation.source_id, "target": relation.target_id, "kind": relation.kind,
            "label": relation.label, "drawn": bool(relation.edge_id)}


# ---------------------------------------------------------------- validation

def _clean_ips(raw):
    values = raw if isinstance(raw, list) else re.split(r"[\s,;]+", str(raw or ""))
    out = []
    for value in values:
        text = str(value).strip()
        if not text:
            continue
        ip = sync.clean_ip(text)
        if not ip:
            raise ValueError(_("«{value}» non è un indirizzo IP valido.").format(value=text[:60]))
        if ip not in out:
            out.append(ip)
    if len(out) > MAX_IPS:
        raise ValueError(_("Al massimo {n} indirizzi IP.").format(n=MAX_IPS))
    return out


def _clean_tags(raw):
    values = raw if isinstance(raw, list) else str(raw or "").split(",")
    out = []
    for value in values:
        tag = " ".join(str(value).split())
        if not tag:
            continue
        if not TAG_RE.match(tag):
            raise ValueError(_("Tag non valido: «{tag}».").format(tag=tag[:40]))
        if tag not in out:
            out.append(tag)
    if len(out) > MAX_TAGS:
        raise ValueError(_("Al massimo {n} tag.").format(n=MAX_TAGS))
    return out


def _text(limit):
    def clean(value):
        if not isinstance(value, str):
            raise ValueError(_("Valore non valido."))
        return value.strip()[:limit]
    return clean


def _port(value):
    if value in (None, ""):
        return None
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 65535:
        raise ValueError(_("La porta va da 1 a 65535."))
    return value


def _choice(choices):
    def clean(value):
        if value not in choices:
            raise ValueError(_("Valore non valido."))
        return value
    return clean


def _bool(value):
    if not isinstance(value, bool):
        raise ValueError(_("Valore non valido."))
    return value


def _monitor(value):
    if value in (None, {}, ""):
        return {}
    cleaned = sync.clean_monitor(value)
    if not cleaned:
        raise ValueError(_("Controllo non valido."))
    return cleaned


CLEANERS = {
    "name": _text(200), "hostname": _text(255), "site": _text(200), "responsible": _text(200), "notes": _text(10000),
    "mac": lambda v: _mac(v), "ip_addresses": _clean_ips, "tags": _clean_tags, "kind": _choice(Asset.Kind.values),
    "show_on_screen": _bool, "monitor": _monitor, "port": _port, "protocol": _choice(["", "tcp", "udp"]),
}


def _mac(value):
    if value in (None, ""):
        return ""
    mac = sync.clean_mac(value)
    if not mac:
        raise ValueError(_("MAC non valido (es. 00:1A:2B:3C:4D:5E)."))
    return mac


def clean_changes(asset, payload) -> dict:
    """{attribute: clean value} from the request. ValueError with a message for the user."""
    changes = {}
    for key, cleaner in CLEANERS.items():
        if key in payload:
            changes[key] = cleaner(payload[key])
    if "parent" in payload:
        changes["parent"] = _parent(asset, payload["parent"])
        if asset.drawn:
            _check_drawn_host(asset.node_type, changes["parent"])
    if asset.drawn and changes.get("kind") == Asset.Kind.SERVICE and asset.node_type != "service":
        raise ValueError(_("Un nodo della lavagna non può essere un servizio."))
    return changes


def _check_drawn_host(node_type, parent):
    """On the board a node is embedded in a drawn host that accepts its type (a VM in a server...)."""
    if parent is None:
        return
    host_type = parent.node_type
    if host_type == "server" and parent.kind == Asset.Kind.VM:
        host_type = "vm"
    if not parent.drawn or node_type not in sync.HOSTS.get(host_type, set()):
        raise ValueError(_("Sulla lavagna può stare dentro a un server, a una macchina virtuale o a un container che lo accetti."))


def _parent(asset, value):
    """The new host of `asset` (None to detach). Same board, alive, and no loops."""
    if value in (None, ""):
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(_("Host non valido."))
    parent = Asset.objects.filter(pk=value, board_id=asset.board_id).alive().first()
    if parent is None:
        raise ValueError(_("L'host deve essere un asset della stessa lavagna."))
    node, seen = parent, set()
    while node is not None and node.pk not in seen:
        if asset.pk is not None and node.pk == asset.pk:
            raise ValueError(_("Un asset non può essere ospitato da se stesso o da ciò che ospita."))
        seen.add(node.pk)
        node = node.parent
    return parent


# ---------------------------------------------------------------- assets

def _filtered(request, assets):
    params = request.GET
    if params.get("node"):
        assets = assets.filter(node_id=params["node"][:64])
    if params.get("site"):
        assets = assets.filter(site=params["site"][:200])
    if params.get("kind"):
        assets = assets.filter(kind__in=params.getlist("kind"))
    if params.get("q"):
        text = params["q"].strip()[:100]
        assets = assets.filter(
            Q(name__icontains=text) | Q(hostname__icontains=text) | Q(ip_addresses__icontains=text)
            | Q(mac__icontains=text) | Q(site__icontains=text) | Q(responsible__icontains=text) | Q(notes__icontains=text)
        )
    return assets


@api_login_required
@require_http_methods(["GET", "POST"])
def asset_collection(request):
    """GET: assets of the readable boards (?board=, node, site, kind, state, q, tag). POST: a new asset (e.g. a VM)."""
    if request.method == "POST":
        return _create_asset(request)
    boards = {b.pk: b for b in readable_boards(request.user)}
    if request.GET.get("board"):
        board, _role, failure = board_param(request)
        if failure:
            return failure
        boards = {board.pk: board}
    assets = _filtered(request, Asset.objects.filter(board_id__in=list(boards)).alive()).select_related("parent")
    effective = effective_for(boards)
    wanted_states = set(request.GET.getlist("state"))
    tag = request.GET.get("tag", "")[:40]
    out = []
    for asset in assets[:5000]:
        board = boards[asset.board_id]
        entry = asset_json(asset, effective, role=board.role_for(request.user), board=board)
        if (wanted_states and entry["state"] not in wanted_states) or (tag and tag not in entry["tags"]):
            continue
        out.append(entry)
    return JsonResponse({"assets": out})


def _create_asset(request):
    payload, failed = read_json_body(request)
    if failed:
        return failed
    board, role, failure = board_param(request, need="edit", value=payload.get("board") or "")
    if failure:
        return failure
    asset = Asset(board=board, origin=Asset.Origin.MANUAL, kind=Asset.Kind.VM)
    try:
        changes = clean_changes(asset, payload)
    except ValueError as problem:
        return error(422, "invalid", str(problem))
    if not (changes.get("name") or "").strip():
        return error(422, "invalid_name", _("Dai un nome all'asset."))
    parent = changes.get("parent")
    if parent is not None and parent.drawn and changes.get("kind", Asset.Kind.VM) in ("vm", "container", "service"):
        return _create_embedded(request, board, role, parent, changes)
    for key, value in changes.items():
        setattr(asset, key, value)
    if asset.kind == Asset.Kind.SERVICE and asset.port and not asset.protocol:
        asset.protocol = Asset.Protocol.TCP
    checked = asset.monitored or (asset.kind == Asset.Kind.SERVICE and asset.port and asset.protocol == "tcp")
    asset.state = State.UNKNOWN if checked else State.UNMONITORED
    asset.save()
    record_event(board, asset=asset, kind="added", user=request.user,
                 message=_("«{name}» aggiunto all'inventario").format(name=asset.name))
    return JsonResponse({"asset": asset_json(asset, effective_for([board.pk]), role=role)}, status=201)


def _create_embedded(request, board, role, parent, changes):
    """A VM, container or service of a server drawn on the board: it is drawn too, embedded in the server."""
    import secrets

    node_type = changes.get("kind", Asset.Kind.VM)
    try:
        _check_drawn_host(node_type, parent)
    except ValueError as problem:
        return error(422, "invalid", str(problem))
    fields = {}
    if changes.get("ip_addresses") and node_type != "service":
        fields["ip"] = changes["ip_addresses"][0]
    if node_type == "service":
        fields["port"] = str(changes.get("port") or "")
        fields["proto"] = (changes.get("protocol") or "tcp").upper()
    node = {"id": "n" + secrets.token_hex(6), "type": node_type, "name": changes["name"], "x": parent.pos_x or 0,
            "y": (parent.pos_y or 0) + 100000, "host": parent.node_id, "fields": fields, "notes": changes.get("notes", ""),
            "custom": [], "ci": 0}
    if changes.get("monitor") and node_type != "service":
        node["monitor"] = changes["monitor"]
    sync.add_node_for(board, node, request.user, origin=Asset.Origin.MANUAL)
    asset = Asset.objects.get(board=board, node_id=node["id"])
    extra = {k: v for k, v in changes.items() if k in ("responsible", "tags", "hostname", "show_on_screen")}
    if extra:
        for key, value in extra.items():
            setattr(asset, key, value)
        asset.save()
    return JsonResponse({"asset": asset_json(asset, effective_for([board.pk]), role=role)}, status=201)


@api_login_required
@require_http_methods(["GET", "PATCH", "DELETE"])
def asset_detail(request, asset_id):
    asset, role, failure = asset_for(request, asset_id, need="edit" if request.method != "GET" else None)
    if failure:
        return failure
    if request.method == "DELETE":
        embedded_leaf = asset.drawn and asset.parent_id and not asset.children.alive().exists() \
            and asset.node_type in ("vm", "container", "service")
        if embedded_leaf:  # a guest drawn inside its server: it can go from here too
            name = asset.name
            sync.remove_node(asset, request.user)
            record_event(asset.board, kind="removed", user=request.user,
                         message=_("«{name}» tolto dalla lavagna").format(name=name))
            return HttpResponse(status=204)
        if asset.drawn:
            return error(409, "drawn", _("È un nodo della lavagna: toglilo dalla lavagna."))
        name = asset.name
        asset.delete()
        record_event(asset.board, kind="removed", user=request.user,
                     message=_("«{name}» tolto dall'inventario").format(name=name))
        return HttpResponse(status=204)
    if request.method == "PATCH":
        payload, failed = read_json_body(request)
        if failed:
            return failed
        try:
            changes = clean_changes(asset, payload)
        except ValueError as problem:
            return error(422, "invalid", str(problem))
        changes = {k: v for k, v in changes.items() if getattr(asset, k) != v}
        if changes:
            sync.write_to_board(asset, changes, request.user)  # what the drawing also holds goes there too
            asset.refresh_from_db()
            for key, value in changes.items():
                setattr(asset, key, value)
            if "monitor" in changes:
                asset.state = State.UNKNOWN if asset.monitored else State.UNMONITORED
            asset.save()
            record_event(asset.board, asset=asset, kind="changed", user=request.user,
                         message=_("«{name}» modificato: {fields}").format(
                             name=asset.name, fields=", ".join(str(Asset._meta.get_field(k).verbose_name) for k in changes)))
    return JsonResponse(_detail_json(asset, role))


def _detail_json(asset, role) -> dict:
    effective = effective_for([asset.board_id])
    children = list(asset.children.alive())
    relations = Relation.objects.filter(Q(source=asset) | Q(target=asset)).select_related("source", "target")
    peers = {}
    for r in relations:
        peers[r.source_id], peers[r.target_id] = r.source, r.target
    events = InventoryEvent.objects.filter(asset=asset).select_related("board", "asset", "user")[:50]
    hosts = Asset.objects.filter(board_id=asset.board_id, kind__in=Asset.HOSTS).alive().exclude(pk=asset.pk)
    return {
        "asset": asset_json(asset, effective, role=role),
        "children": [asset_json(c, effective, board=asset.board) for c in children],
        "relations": [relation_json(r) | {"peer": (r.target if r.source_id == asset.pk else r.source).name} for r in relations],
        "events": [event_json(e) for e in events],
        "hosts": [{"id": h.pk, "name": h.name or h.ip, "kind": h.kind} for h in hosts],
        "parent_name": asset.parent.name if asset.parent_id and asset.parent else "",
    }


@api_login_required
@require_http_methods(["GET"])
def asset_history(request, asset_id):
    """Check results of the last ?hours= (default 24, at most the retention): the latency chart."""
    asset, _role, failure = asset_for(request, asset_id)
    if failure:
        return failure
    try:
        hours = max(1, min(int(request.GET.get("hours") or 24), 24 * 31))
    except ValueError:
        hours = 24
    since = timezone.now() - timedelta(hours=hours)
    rows = AssetStatus.objects.filter(asset=asset, checked_at__gte=since).order_by("checked_at")[:5000]
    return JsonResponse({"samples": [
        {"t": iso(r.checked_at), "result": r.result, "latency_ms": r.latency_ms, "port": r.port, "protocol": r.protocol}
        for r in rows
    ]})


# ---------------------------------------------------------------- relations

@api_login_required
@require_http_methods(["POST"])
def relation_collection(request):
    """A relation added in the inventory ({source, target, kind}). Board links are added by drawing them."""
    payload, failed = read_json_body(request)
    if failed:
        return failed
    source, _role, failure = asset_for(request, payload.get("source") if isinstance(payload.get("source"), int) else 0, need="edit")
    if failure:
        return failure
    target = Asset.objects.filter(pk=payload.get("target") if isinstance(payload.get("target"), int) else 0,
                                  board_id=source.board_id).alive().first()
    if target is None or target.pk == source.pk:
        return error(422, "invalid_target", _("La destinazione deve essere un altro asset della stessa lavagna."))
    kind = payload.get("kind", Relation.Kind.DEPENDS_ON)
    if kind not in Relation.Kind.values:
        return error(422, "invalid_kind", _("Tipo di relazione non valido."))
    relation, _created = Relation.objects.get_or_create(board_id=source.board_id, source=source, target=target, kind=kind,
                                                        edge_id="", defaults={"label": str(payload.get("label") or "")[:200]})
    return JsonResponse({"relation": relation_json(relation)}, status=201)


@api_login_required
@require_http_methods(["DELETE"])
def relation_detail(request, relation_id):
    relation = Relation.objects.select_related("source").filter(pk=relation_id).first()
    if relation is None:
        return error(404, "not_found", _("Relazione non trovata."))
    _asset, _role, failure = asset_for(request, relation.source_id, need="edit")
    if failure:
        return failure
    if relation.edge_id:
        return error(409, "drawn", _("È un collegamento della lavagna: toglilo dalla lavagna."))
    relation.delete()
    return HttpResponse(status=204)


# ---------------------------------------------------------------- overview, events, map

def _boards_for_request(request):
    """(boards by pk, error): ?board= narrows to one board."""
    if request.GET.get("board"):
        board, _role, failure = board_param(request)
        return ({board.pk: board} if board else {}), failure
    return {b.pk: b for b in readable_boards(request.user)}, None


@api_login_required
@require_http_methods(["GET"])
def summary(request):
    """The summary band: how many assets are up, degraded, down, unmonitored; items to approve; latest events."""
    boards, failure = _boards_for_request(request)
    if failure:
        return failure
    if features.enabled("agents"):
        from .host_agents import expire_silent

        expire_silent()  # cheap: only agents that have gone quiet change anything
    effective = effective_for(boards)
    counts = {state: 0 for state in State.values}
    for entry in effective.values():
        counts[entry["state"]] = counts.get(entry["state"], 0) + 1
    pending = DiscoveredItem.objects.filter(board_id__in=list(boards), state=DiscoveredItem.State.PENDING)
    events = InventoryEvent.objects.filter(board_id__in=list(boards)).select_related("board", "asset", "user")[:10]
    sites = (Asset.objects.filter(board_id__in=list(boards)).alive().exclude(site="")
             .values_list("site", flat=True).distinct().order_by("site"))
    return JsonResponse({
        "counts": counts, "total": len(effective), "pending": pending.count(),
        "events": [event_json(e) for e in events],
        "last_event": InventoryEvent.objects.filter(board_id__in=list(boards)).values_list("id", flat=True).first() or 0,
        "boards": [{"id": b.public_id, "name": b.name, "can_edit": Board.can_edit(b.role_for(request.user))} for b in boards.values()],
        "sites": list(sites)[:500],
        "server_time": iso(timezone.now()),
    })


@api_login_required
@require_http_methods(["GET"])
def event_collection(request):
    """Timeline: ?board=, ?after=<id> (newer only), ?before=<id> (older only), ?kind=, ?asset=, ?limit= (100, max 500)."""
    boards, failure = _boards_for_request(request)
    if failure:
        return failure
    events = InventoryEvent.objects.filter(board_id__in=list(boards)).select_related("board", "asset", "user")
    try:
        after = int(request.GET.get("after") or 0)
        before = int(request.GET.get("before") or 0)
        limit = max(1, min(int(request.GET.get("limit") or 100), 500))
    except ValueError:
        return error(422, "invalid", _("Parametri non validi."))
    if after:
        events = events.filter(id__gt=after)
    if before:
        events = events.filter(id__lt=before)
    if request.GET.get("kind"):
        events = events.filter(kind__in=request.GET.getlist("kind"))
    if request.GET.get("asset", "").isdigit():
        events = events.filter(asset_id=int(request.GET["asset"]))
    return JsonResponse({"events": [event_json(e) for e in events[:limit]]})


@api_login_required
@require_http_methods(["GET"])
def board_map(request):
    """Everything the dashboard map draws for one board: assets (drawn and hosted), relations, zones."""
    board, role, failure = board_param(request)
    if failure:
        return failure
    assets = list(Asset.objects.filter(board=board).alive())
    effective = effective_for([board.pk])
    relations = Relation.objects.filter(board=board, source__removed_at__isnull=True, target__removed_at__isnull=True)
    zones = board.data.get("zones") if isinstance(board.data, dict) else None
    return JsonResponse({
        "board": {"id": board.public_id, "name": board.name, "can_edit": Board.can_edit(role)},
        "assets": [asset_json(a, effective, board=board) for a in assets],
        "relations": [relation_json(r) for r in relations],
        "zones": [
            {k: z.get(k) for k in ("id", "name", "x", "y", "w", "h", "ci")}
            for z in zones or [] if isinstance(z, dict)
        ][:200],
        "pending": DiscoveredItem.objects.filter(board=board, state=DiscoveredItem.State.PENDING).count(),
    })


@api_login_required
@require_http_methods(["GET"])
def board_collection(request):
    """Network boards the user can open, with how many assets and items to approve."""
    boards = readable_boards(request.user).annotate(
        asset_count=Count("assets", filter=Q(assets__removed_at__isnull=True), distinct=True),
        pending_count=Count("discovered", filter=Q(discovered__state=DiscoveredItem.State.PENDING), distinct=True),
    )
    return JsonResponse({"boards": [
        {"id": b.public_id, "name": b.name, "assets": b.asset_count, "pending": b.pending_count,
         "can_edit": Board.can_edit(b.role_for(request.user))}
        for b in boards
    ]})
