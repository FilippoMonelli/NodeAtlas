"""HTML pages: board list, editor, sharing, profile."""

from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_POST

from . import archive, bulk_import, ods
from .api import duplicate_board
from .forms import ProfileForm
from .models import Board, BoardMember, UserProfile


def is_fetch(request) -> bool:
    """A request from the page scripts (web/js/page.js): they want 204, not a redirect."""
    return request.headers.get("X-Requested-With") == "fetch"


def accessible_board(request, public_id, *, need=None):
    """Board the user has access to, otherwise 404. `need`: 'edit' or 'owner'."""
    board = get_object_or_404(Board.objects.select_related("owner"), public_id=public_id)
    role = board.role_for(request.user)
    if not Board.allows(role, need):
        raise Http404
    return board, role


def structure_of(board: Board, user, *, visible_ids=None) -> dict:
    """
    What deleting this board affects in the hierarchy: the board it is a sub-project of (at most one) and how many
    sub-projects it contains. `parent_name` is empty when the user cannot see the parent.
    For a list of boards, load them with select_related("parent_link__parent") and a `child_count` annotation,
    and pass the ids of the boards the user can see: then it needs no query.
    """
    link = getattr(board, "parent_link", None)
    parent = link.parent if link else None
    visible = (lambda p: p.pk in visible_ids) if visible_ids is not None else (lambda p: p.role_for(user) is not None)
    return {
        "has_parent": parent is not None,
        "parent_name": parent.name if parent is not None and visible(parent) else "",
        "children": board.child_count if hasattr(board, "child_count") else board.child_links.count(),
    }


def delete_warning(board, structure) -> str:
    """Confirmation text before deleting (stricter if the board is part of a hierarchy)."""
    children = structure["children"]
    if not (structure["has_parent"] or children):
        return _("Eliminare «{name}»? L’operazione non si può annullare.").format(name=board.name)
    parts = [_("Attenzione.")]
    if structure["parent_name"]:
        parts.append(_("«{name}» è il sotto-progetto di un nodo di «{parent}»: il nodo resterà e mostrerà che la lavagna collegata non esiste più.").format(
            name=board.name, parent=structure["parent_name"]))
    elif structure["has_parent"]:
        parts.append(_("«{name}» è il sotto-progetto di un nodo di un’altra lavagna: il nodo resterà e mostrerà che la lavagna collegata non esiste più.").format(
            name=board.name))
    if children:
        parts.append(ngettext(
            "Contiene {n} sotto-progetto, che resterà come lavagna indipendente.",
            "Contiene {n} sotto-progetti, che resteranno come lavagne indipendenti.",
            children,
        ).format(n=children))
    parts.append(_("Eliminare comunque?"))
    parts.append(_("L’operazione non si può annullare."))
    return " ".join(parts)


@login_required
@require_http_methods(["GET", "POST"])
def board_list(request):
    if request.method == "POST":
        kind = request.POST.get("kind", "")
        if kind not in Board.Kind.values:
            # The kind is chosen explicitly at creation: there is no fallback kind.
            messages.error(request, _("Scegli il tipo di lavagna: schema dei backup o schema di rete."))
            return redirect("board-list")
        board = Board.new(request.user, request.POST.get("name"), kind)
        return redirect("board-editor", public_id=board.public_id)

    record = UserProfile.of_request(request) or UserProfile(user=request.user)
    shown = {Board.Kind.BACKUP: record.show_backup, Board.Kind.NETWORK: record.show_network}
    # A fixed number of queries however many boards there are: role, parent and children come with the list.
    boards = list(
        Board.objects.visible_to(request.user).with_role(request.user)
        .select_related("owner", "parent_link__parent").annotate(child_count=Count("child_links", distinct=True))
        .order_by("-updated_at")  # needed: Meta.ordering does not apply to queries with an aggregate
    )
    visible_ids = {board.pk for board in boards}
    for board in boards:
        board.my_role = board.role_for(request.user)
        board.structure = structure_of(board, request.user, visible_ids=visible_ids)
        link = getattr(board, "parent_link", None)
        board.parent_board = link.parent if link and link.parent_id in visible_ids else None
        children = board.structure["children"]
        board.children_text = ngettext("{n} sotto-progetto", "{n} sotto-progetti", children).format(n=children) if children else ""
        board.confirm_text = delete_warning(board, board.structure)
        board.visible = shown.get(board.kind, True)
    visible = sum(1 for b in boards if b.visible)
    if not boards:
        empty = "none"
    elif not any(shown.values()):
        empty = "off"
    elif not visible:
        empty = "filtered"
    else:
        empty = ""
    return render(request, "boards/list.html", {
        "kinds": Board.Kind.choices,
        "boards": boards,
        "view": record.board_view,
        "filters": [
            (value, label, shown[value], sum(1 for b in boards if b.kind == value))
            for value, label in Board.Kind.choices
        ],
        "empty": empty,
    })


@login_required
@require_POST
def profile_board_list(request):
    """
    View (list or grid) and kinds shown in the board list, saved in the profile.
    A single field can be sent: the others stay as they are. From JavaScript it answers 204.
    """
    changes = {}
    if "view" in request.POST:
        if request.POST["view"] not in dict(UserProfile.BOARD_VIEWS):
            return HttpResponse(status=400)
        changes["board_view"] = request.POST["view"]
    for kind in Board.Kind.values:
        if kind in request.POST:
            if request.POST[kind] not in ("0", "1"):
                return HttpResponse(status=400)
            changes["show_" + kind] = request.POST[kind] == "1"
    if changes:
        UserProfile.objects.update_or_create(user=request.user, defaults=changes)
    if is_fetch(request):
        return HttpResponse(status=204)
    return redirect("board-list")


def _optional_url(name) -> str:
    """The URL of a page of another app, or "" when that app does not provide it."""
    from django.urls import NoReverseMatch

    try:
        return reverse(name)
    except NoReverseMatch:
        return ""


@login_required
@ensure_csrf_cookie
def board_editor(request, public_id):
    board, role = accessible_board(request, public_id)
    config = {
        "boardId": board.public_id,
        "appName": settings.APP_NAME,
        "apiBase": reverse("api-boards"),
        "canEdit": Board.can_edit(role),
        "role": role,
        "listUrl": reverse("board-list"),
        "boardUrl": reverse("board-editor", args=["__ID__"]),
        "kind": board.kind,
        "importUrl": reverse("board-import", args=[board.public_id]) if Board.can_edit(role) else "",
        "docsUrl": reverse("wiki-board-pages", args=[board.public_id]),
        "inventoryBase": reverse("api-inventory-boards").removesuffix("boards/"),
        "dashboardUrl": _optional_url("dashboard"),
        "features": sorted(settings.FEATURES),
    }
    return render(request, "boards/editor.html", {"board": board, "role": role, "config": config})


@login_required
@require_http_methods(["GET", "POST"])
def board_share(request, public_id):
    board, _role = accessible_board(request, public_id, need="owner")
    User = get_user_model()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "add":
            username = request.POST.get("username", "").strip()
            role = request.POST.get("role")
            user = User.objects.filter(**{User.USERNAME_FIELD: username}, is_active=True).first()
            if role not in BoardMember.Role.values:
                messages.error(request, _("Ruolo non valido."))
            elif user is None:
                messages.error(request, _("Utente «{username}» non trovato.").format(username=username))
            elif user.pk == board.owner_id:
                messages.error(request, _("Il proprietario ha già accesso completo."))
            else:
                BoardMember.objects.update_or_create(board=board, user=user, defaults={"role": role})
                messages.success(request, _("Condivisa con {username}.").format(username=user.get_username()))
        elif action in ("remove", "change"):
            member = get_object_or_404(BoardMember, board=board, pk=request.POST.get("member"))
            if action == "remove":
                member.delete()
                messages.success(request, _("Condivisione rimossa."))
            elif request.POST.get("role") in BoardMember.Role.values:
                member.role = request.POST["role"]
                member.save(update_fields=["role"])
                messages.success(request, _("Ruolo aggiornato."))
        return redirect("board-share", public_id=board.public_id)

    return render(request, "boards/share.html", {
        "board": board,
        "members": board.members.select_related("user").order_by("user__username"),
        "roles": BoardMember.Role.choices,
    })


@login_required
@require_POST
def board_delete(request, public_id):
    board, _role = accessible_board(request, public_id, need="owner")
    structure = structure_of(board, request.user)
    if (structure["has_parent"] or structure["children"]) and request.POST.get("confirm_structure") != "1":
        messages.error(request, _("«{name}» fa parte di una gerarchia di sotto-progetti: serve la conferma esplicita.").format(name=board.name))
        return redirect("board-list")
    board.delete()
    messages.success(request, _("Lavagna «{name}» eliminata.").format(name=board.name))
    return redirect("board-list")


@login_required
@require_POST
def board_duplicate(request, public_id):
    """Creates a copy (a new board owned by whoever duplicates it): also useful as a template."""
    board, _role = accessible_board(request, public_id)
    copy = duplicate_board(board, request.user)
    messages.success(request, _("Creata «{name}».").format(name=copy.name))
    return redirect("board-editor", public_id=copy.public_id)


def _safe_next(request, fallback, target=None):
    """The return address, only if it is on this site (no open redirects or javascript: links)."""
    target = request.POST.get("next") if target is None else target
    if not target or not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return fallback
    return target


@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    """Personal details, profile picture and preferences (language and theme also apply to the admin panel)."""
    record, _created = UserProfile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, user=request.user, profile=record)
        if form.is_valid():
            form.save()
            messages.success(request, _("Preferenze salvate."))
            return redirect(_safe_next(request, reverse("profile")))
        messages.error(request, _("Controlla i campi segnalati: non è stato salvato nulla."))
    else:
        form = ProfileForm(user=request.user, profile=record)
    raw_next = request.POST.get("next") if request.method == "POST" else request.GET.get("next")
    return render(request, "boards/profile.html", {
        "form": form,
        "personal_fields": [form[name] for name in ("first_name", "last_name", "email", "phone", "job_title")],
        "has_avatar": bool(record.avatar_type),
        "next": _safe_next(request, "", raw_next or ""),
        "back": _safe_next(request, reverse("board-list"), raw_next or ""),
    })


@login_required
@require_http_methods(["GET"])
def profile_avatar(request):
    """The signed-in user's profile picture (the type is the one read from the bytes, not the declared one)."""
    record = UserProfile.objects.filter(user=request.user).only("avatar", "avatar_type").first()
    if not record or not record.avatar_type:
        raise Http404
    response = HttpResponse(bytes(record.avatar), content_type=record.avatar_type)
    response["Cache-Control"] = "private, max-age=86400"
    response["Content-Disposition"] = "inline"
    return response


@login_required
@require_POST
def profile_theme(request):
    """Quick theme change from the user menu. From JavaScript (fetch) it answers 204 without reloading."""
    theme = request.POST.get("theme", "")
    if theme not in dict(UserProfile.THEMES):
        return HttpResponse(status=400)
    UserProfile.objects.update_or_create(user=request.user, defaults={"theme": theme})
    if is_fetch(request):
        return HttpResponse(status=204)
    return redirect(_safe_next(request, reverse("board-list")))


# ------------------------------------------------------------------------- board export and import

@login_required
@require_http_methods(["GET"])
def boards_export(request):
    """One board → .brd file; several boards → .zip with one .brd each. Read access is enough."""
    ids = list(dict.fromkeys(request.GET.getlist("id")))
    if not ids:
        messages.error(request, _("Seleziona almeno una lavagna da esportare."))
        return redirect("board-list")
    found = {b.public_id: b for b in Board.objects.visible_to(request.user).filter(public_id__in=ids)}
    if len(found) != len(ids):
        raise Http404
    boards = [found[i] for i in ids]
    if len(boards) == 1:
        content, filename, kind = archive.board_bytes(boards[0]), archive.file_stem(boards[0].name) + archive.EXTENSION, archive.BRD_TYPE
    else:
        content = archive.archive_bytes(boards)
        filename, kind = f"lavagne-{timezone.localdate():%Y-%m-%d}.zip", "application/zip"
    response = HttpResponse(content, content_type=kind)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required
@require_POST
def boards_import(request):
    """Editor .brd, .zip or .json files (even more than one): all or nothing, new boards owned by the importer."""
    uploads = request.FILES.getlist("file")
    if not uploads:
        messages.error(request, _("Scegli il file da importare (.brd o .zip)."))
        return redirect("board-list")
    try:
        if sum(u.size for u in uploads) > archive.MAX_UPLOAD_BYTES:
            raise archive.ArchiveError(_("Il file è troppo grande (massimo {mb} MB).").format(mb=archive.MAX_UPLOAD_BYTES // (1024 * 1024)))
        incoming = []
        for upload in uploads:
            incoming += archive.read_upload(upload.name[:120], upload.read())
        result = archive.import_boards(incoming, request.user)
    except archive.ArchiveError as problem:
        messages.error(request, _("Importazione non riuscita, non è stato creato nulla. {problem}").format(problem=problem))
        return redirect("board-list")
    count = len(result.boards)
    if count == 1:
        text = _("Importata «{name}».").format(name=result.boards[0].name)
    else:
        text = ngettext("Importata {n} lavagna.", "Importate {n} lavagne.", count).format(n=count)
    if result.unlinked:
        text += " " + ngettext(
            "{n} sotto-progetto puntava a una lavagna non inclusa nell’importazione: il nodo resta, scollegato.",
            "{n} sotto-progetti puntavano a lavagne non incluse nell’importazione: i nodi restano, scollegati.",
            result.unlinked,
        ).format(n=result.unlinked)
    messages.success(request, text)
    return redirect("board-list")


# ------------------------------------------------------------------------- bulk import

SESSION_KEY = "bulk_import"


def request_lang(request) -> str:
    """'en' or 'it': the language of the import template and of its messages."""
    return "en" if (getattr(request, "LANGUAGE_CODE", "it") or "it").startswith("en") else "it"


def _import_context(board, lang, **extra):
    types = [bulk_import.type_label(t, lang) for t in bulk_import.types_for(board.kind)]
    return {"board": board, "types": types, "headers": bulk_import.SHEETS[lang], **extra}


@login_required
@require_http_methods(["GET"])
def board_import_template(request, public_id):
    """Downloads the ODS template (empty, or filled in with an example) for this board's kind."""
    board, _role = accessible_board(request, public_id, need="edit")
    example = request.GET.get("example") == "1"
    lang = request_lang(request)
    data = bulk_import.build_template(board.kind, lang, example=example)
    stem = ("import-template" if lang == "en" else "template-importazione") + ("-example" if example and lang == "en" else "-esempio" if example else "")
    response = HttpResponse(data, content_type=ods.MIMETYPE)
    response["Content-Disposition"] = f'attachment; filename="{stem}-{board.kind}.ods"'
    return response


def _summary(plan):
    counts = {}
    for node in plan.nodes:
        counts[node["type"]] = counts.get(node["type"], 0) + 1
    return [(bulk_import.type_label(t, plan.lang), n) for t, n in counts.items()]


@login_required
@require_http_methods(["GET", "POST"])
def board_import(request, public_id):
    """Dedicated section: template, file upload and check, preview, confirmation."""
    board, role = accessible_board(request, public_id, need="edit")
    data = board.data if isinstance(board.data, dict) else {}
    existing = [n for n in data.get("nodes") or [] if isinstance(n, dict)]
    lang = request_lang(request)

    if request.method == "POST" and request.POST.get("action") == "confirm":
        saved = request.session.get(SESSION_KEY) or {}
        if saved.get("board") != board.public_id:
            messages.error(request, _("L’anteprima è scaduta: carica di nuovo il file."))
            return redirect("board-import", public_id=board.public_id)
        plan = bulk_import.Plan(kind=saved["kind"], lang=saved["lang"], nodes=saved["nodes"], links=saved["links"])
        try:
            nodes, links = bulk_import.apply_plan(board, plan, request.user)
        except bulk_import.ImportConflict as conflict:
            request.session.pop(SESSION_KEY, None)
            messages.error(request, str(conflict))
            return redirect("board-import", public_id=board.public_id)
        request.session.pop(SESSION_KEY, None)
        messages.success(request, _("Importati {nodes} nodi e {links} collegamenti. Si possono annullare dalla cronologia delle versioni.").format(nodes=nodes, links=links))
        return redirect("board-import", public_id=board.public_id)

    if request.method == "POST":
        request.session.pop(SESSION_KEY, None)
        upload = request.FILES.get("file")
        if upload is None:
            messages.error(request, _("Scegli il file ODS da caricare."))
            return redirect("board-import", public_id=board.public_id)
        if upload.size > bulk_import.MAX_FILE_BYTES:
            plan = bulk_import.Plan(kind=board.kind, lang=lang, problems=[bulk_import.Problem("", None, _("Il file è troppo grande."))])
        else:
            plan = bulk_import.parse_workbook(
                BytesIO(upload.read()), board.kind, lang=lang,
                existing_names=[n.get("name", "") for n in existing],
                existing_nodes=len(existing), existing_edges=len(data.get("edges") or []),
            )
        context = _import_context(board, lang=lang, filename=upload.name[:120])
        if plan.problems:
            shown = plan.problems[:100]
            return render(request, "boards/import.html", {**context, "problems": shown, "hidden_problems": len(plan.problems) - len(shown)})
        request.session[SESSION_KEY] = {
            "board": board.public_id, "kind": plan.kind, "lang": plan.lang, "filename": upload.name[:120],
            "nodes": plan.nodes, "links": plan.links,
        }
        return render(request, "boards/import.html", {
            **context, "plan": plan, "summary": _summary(plan),
            "preview": [{"name": n["name"], "label": bulk_import.type_label(n["type"], plan.lang), "count": n["count"], "labels": n["labels"]} for n in plan.nodes[:40]],
            "more_nodes": max(0, len(plan.nodes) - 40),
            "ports_total": sum(n["count"] for n in plan.nodes),
        })

    return render(request, "boards/import.html", _import_context(board, lang=lang))
