"""JSON API used by the frontend. Session authentication; write methods require the CSRF token."""

import ipaddress
import json
from functools import wraps

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import IntegrityError
from django.http import JsonResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from . import mirror
from .models import Board, BoardLink, BoardVersion, RevisionConflict

MAX_NODES = 2000
MAX_EDGES = 5000


def error(status: int, code: str, message: str, **extra) -> JsonResponse:
    return JsonResponse({"detail": {"code": code, "message": message, **extra}}, status=status)


def client_ip(request) -> str | None:
    """
    The client's address. Behind the reverse proxy REMOTE_ADDR is the proxy's: the client is the last entry
    of X-Forwarded-For, the one the proxy added (earlier entries come from the client and can be forged).
    """
    if settings.BEHIND_HTTPS_PROXY:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").rsplit(",", 1)[-1].strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return request.META.get("REMOTE_ADDR") or None


def api_login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return error(401, "unauthenticated", _("Sessione scaduta: accedi di nuovo."))
        return view(request, *args, **kwargs)

    return wrapper


def board_json(board: Board, role: str, data=None) -> dict:
    return {
        "id": board.public_id,
        "name": board.name,
        "kind": board.kind,
        "data": board.data if data is None else data,
        "rev": board.rev,
        "role": role,
        "can_edit": Board.can_edit(role),
        "updated_at": board.updated_at.isoformat(),
    }


def summary_json(board: Board, user) -> dict:
    return {
        "id": board.public_id,
        "name": board.name,
        "kind": board.kind,
        "owner": board.owner.get_username(),
        "role": board.role_for(user),
        "rev": board.rev,
        "updated_at": board.updated_at.isoformat(),
    }


def read_json_body(request):
    """Returns (data, None) or (None, error response)."""
    try:
        body = request.body
    except RequestDataTooBig:
        return None, error(413, "too_large", _("La lavagna è troppo grande."))
    if len(body) > settings.MAX_BOARD_BYTES:
        return None, error(413, "too_large", _("La lavagna è troppo grande."))
    try:
        payload = json.loads(body or b"null")
    except ValueError:
        return None, error(400, "invalid_json", _("Il corpo non è un JSON valido."))
    if not isinstance(payload, dict):
        return None, error(400, "invalid_body", _("Il corpo deve essere un oggetto JSON."))
    return payload, None


def validate_board_data(data) -> str | None:
    if not isinstance(data, dict):
        return _("`data` deve essere un oggetto.")
    for key, limit in (("nodes", MAX_NODES), ("edges", MAX_EDGES)):
        if key in data:
            if not isinstance(data[key], list):
                return _("`data.{key}` deve essere un elenco.").format(key=key)
            if len(data[key]) > limit:
                return _("Troppi elementi in `data.{key}` (massimo {limit}).").format(key=key, limit=limit)
    if "name" in data and not isinstance(data["name"], str):
        return _("`data.name` deve essere una stringa.")
    return None


@api_login_required
@require_http_methods(["GET", "POST"])
def board_collection(request):
    if request.method == "GET":
        boards = Board.objects.visible_to(request.user).with_role(request.user).select_related("owner")
        return JsonResponse({"boards": [summary_json(b, request.user) for b in boards]})

    payload, failure = read_json_body(request)
    if failure:
        return failure
    kind = payload.get("kind", Board.Kind.BACKUP)
    if kind not in Board.Kind.values:
        return error(422, "invalid_kind", _("`kind` deve essere uno tra: {kinds}.").format(kinds=", ".join(Board.Kind.values)))
    board = Board.new(request.user, payload.get("name"), kind)
    return JsonResponse(board_json(board, "owner"), status=201)


@api_login_required
@require_http_methods(["GET", "PUT"])
def board_detail(request, public_id):
    board, role, failure = _board_for(request, public_id, need="edit" if request.method == "PUT" else None)
    if failure:
        return failure

    if request.method == "GET":
        data = mirror.refresh(board, request.user)  # uplinks and copies as the parent board has them now
        return JsonResponse({**board_json(board, role, data), "ancestors": ancestors_json(board, request.user)})

    payload, failure = read_json_body(request)
    if failure:
        return failure
    data = payload.get("data")
    problem = validate_board_data(data)
    if problem:
        return error(422, "invalid_data", problem)
    base_rev = payload.get("base_rev")
    if not isinstance(base_rev, int) or isinstance(base_rev, bool) or base_rev < 0:
        return error(422, "invalid_base_rev", _("`base_rev` deve essere un intero >= 0."))

    problem = BoardLink.validate(board, data, request.user)
    if problem:
        return error(422, "invalid_subproject", problem)

    force = request.GET.get("force", "").lower() in ("1", "true", "yes")
    children = list(BoardLink.objects.filter(parent=board).values_list("child_id", flat=True))
    try:
        board.save_content(data, base_rev, force=force, author=request.user)
    except IntegrityError:  # someone else has just linked the same child board
        return error(422, "invalid_subproject", _("Quella lavagna è appena stata collegata altrove: riprova."))
    except RevisionConflict as conflict:
        return error(
            409, "revision_conflict",
            _("La lavagna è stata modificata da qualcun altro."), rev=conflict.current_rev,
        )
    mirror.after_save(board, request.user, children)
    board.refresh_from_db()
    return JsonResponse(board_json(board, role))


def version_json(version, *, with_data=False) -> dict:
    data = version.data if isinstance(version.data, dict) else {}
    out = {
        "id": version.pk,
        "rev": version.rev,
        "name": version.name,
        "author": version.author.get_username() if version.author else None,
        "label": version.label,
        "created_at": version.created_at.isoformat(),
        "updated_at": version.updated_at.isoformat(),
        "nodes": len(data.get("nodes") or []),
        "edges": len(data.get("edges") or []),
    }
    if with_data:
        out["data"] = data
    return out


def _board_for(request, public_id, *, need=None, forbidden=None):
    """
    (board, role, error response). `need`: None, 'edit' or 'owner' (see Board.allows); `forbidden` is the
    message when the access is not enough. 404 both for missing boards and for boards without access:
    it does not reveal what exists.
    """
    board = Board.objects.filter(public_id=public_id).first()
    role = board.role_for(request.user) if board else None
    if role is None:
        return None, None, error(404, "not_found", _("Lavagna non trovata."))
    if not Board.allows(role, need):
        return None, None, error(403, "forbidden", forbidden or _("Hai accesso in sola lettura a questa lavagna."))
    return board, role, None


@api_login_required
@require_http_methods(["GET"])
def version_collection(request, public_id):
    board, _role, failure = _board_for(request, public_id)
    if failure:
        return failure
    versions = board.versions.select_related("author")[:BoardVersion.KEEP]
    return JsonResponse({"versions": [version_json(v) for v in versions]})


@api_login_required
@require_http_methods(["GET"])
def version_detail(request, public_id, version_id):
    board, _role, failure = _board_for(request, public_id)
    if failure:
        return failure
    version = board.versions.select_related("author").filter(pk=version_id).first()
    if not version:
        return error(404, "not_found", _("Versione non trovata."))
    return JsonResponse(version_json(version, with_data=True))


@api_login_required
@require_http_methods(["POST"])
def version_restore(request, public_id, version_id):
    """Puts the content of a past version back as a new revision (the history stays)."""
    board, role, failure = _board_for(request, public_id, need="edit")
    if failure:
        return failure
    version = board.versions.filter(pk=version_id).first()
    if not version:
        return error(404, "not_found", _("Versione non trovata."))
    when = timezone.localtime(version.updated_at).strftime("%d/%m/%Y %H:%M")
    data = BoardLink.sanitize(board, version.data, request.user)
    children = list(BoardLink.objects.filter(parent=board).values_list("child_id", flat=True))
    board.save_content(data, 0, force=True, author=request.user, label=_("Ripristino della versione del {when}").format(when=when))
    mirror.after_save(board, request.user, children, restored=True)
    board.refresh_from_db()
    return JsonResponse(board_json(board, role))


def duplicate_board(source: Board, user) -> Board:
    """A copy (useful as a template): the new owner is whoever duplicates it, with no shares."""
    copy = Board.new(user, _("{name} (copia)").format(name=source.name), source.kind)
    data = dict(source.data) if isinstance(source.data, dict) else {}
    # The copy cannot point to the same child boards (each has a single parent): the nodes stay, unlinked.
    data["nodes"] = [
        {key: value for key, value in node.items() if key != "sub"} if isinstance(node, dict) else node
        for node in data.get("nodes") or []
    ]
    data["name"] = copy.name
    copy.save_content(data, copy.rev, author=user, label=_("Copia di «{name}»").format(name=source.name)[:100])
    return copy


def ancestors_json(board: Board, user) -> list[dict]:
    """
    From the root to the direct parent, for the breadcrumbs. A level without access does not reveal its name.
    `can_edit`: whether the user can change that board (the copies of the direct parent's nodes are edited there too).
    """
    out = []
    for link in reversed(BoardLink.ancestor_links(board)):
        parent = link.parent
        role = parent.role_for(user)
        if role is None:
            out.append({"id": None, "name": None, "node": None, "can_edit": False})
        else:
            out.append({"id": parent.public_id, "name": parent.name, "node": link.node_id, "can_edit": Board.can_edit(role)})
    return out


@api_login_required
@require_http_methods(["GET"])
def subproject_status(request, public_id):
    """For each sub-project node: the child board exists, is not accessible, or no longer exists."""
    board, _role, failure = _board_for(request, public_id)
    if failure:
        return failure
    targets = [target for _node_id, target in BoardLink.references(board.data)]
    children = {b.public_id: b for b in Board.objects.with_role(request.user).filter(public_id__in=set(targets))}
    linked = set(BoardLink.objects.filter(parent=board, child__in=children.values()).values_list("child_id", flat=True)) if children else set()
    result = {}
    for target in targets:
        child = children.get(target)
        if child is None or child.pk not in linked:
            result[target] = {"status": "missing"}
        elif child.role_for(request.user) is None:
            result[target] = {"status": "denied"}
        else:
            data = child.data if isinstance(child.data, dict) else {}
            result[target] = {
                "status": "ok", "name": child.name, "kind": child.kind,
                "nodes": len(data.get("nodes") or []), "edges": len(data.get("edges") or []),
                "can_edit": Board.can_edit(child.role_for(request.user)),
                # what the child links to each port of the node, inside (port number -> [{name, type, port}])
                "ports": {str(port): peers for port, peers in mirror.inside_ports(data).items()},
            }
    return JsonResponse({"subprojects": result})


@api_login_required
@require_http_methods(["GET"])
def subproject_candidates(request, public_id):
    """Boards this user can use as a sub-project: accessible, free and not creating cycles."""
    board, _role, failure = _board_for(request, public_id, need="edit")
    if failure:
        return failure
    blocked = {board.pk, *BoardLink.ancestor_ids(board)}
    boards = (
        Board.objects.visible_to(request.user).with_role(request.user).select_related("owner")
        .exclude(pk__in=blocked).filter(parent_link__isnull=True)
    )
    return JsonResponse({"boards": [summary_json(b, request.user) for b in boards]})


def health(request):
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
