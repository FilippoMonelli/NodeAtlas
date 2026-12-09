"""Documentation pages: spaces, pages, editor, history, attachments, links with the boards."""

import difflib
from functools import wraps
from urllib.parse import quote, urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from boards.bulk_import import TYPES as NODE_TYPES
from boards.models import Board, BoardMember, RevisionConflict

from . import markup
from .models import Attachment, Page, PageLink, PageVersion, Space, SpaceMember, allows, can_edit

# Pages show text written by users: even if something slipped through the HTML cleaning,
# the browser would refuse inline scripts and scripts from other sites.
CSP = "; ".join([
    "default-src 'self'",
    "img-src 'self' data:",
    "style-src 'self' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "script-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


def with_csp(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        response = view(request, *args, **kwargs)
        response.setdefault("Content-Security-Policy", CSP)
        return response
    return wrapper


def is_fetch(request) -> bool:
    return request.headers.get("X-Requested-With") == "fetch"


def max_attachment_bytes() -> int:
    return getattr(settings, "WIKI_MAX_ATTACHMENT_BYTES", 25 * 1024 * 1024)


# ------------------------------------------------------------------------- access

def accessible_space(request, space_id, *, need=None):
    """Space the user has access to, otherwise 404. `need`: 'edit' or 'owner'."""
    space = get_object_or_404(Space.objects.select_related("owner"), public_id=space_id)
    role = space.role_for(request.user)
    if not allows(role, need):
        raise Http404
    return space, role


def accessible_page(request, space_id, slug, *, need=None):
    space, role = accessible_space(request, space_id, need=need)
    page = get_object_or_404(Page.objects.select_related("updated_by", "parent"), space=space, slug=slug)
    page.space = space
    return space, role, page


def page_url(page) -> str:
    return reverse("wiki-page", args=[page.space.public_id, page.slug])


# ------------------------------------------------------------------------- rendering

class PageContext(markup.Context):
    """Resolves links for one page as seen by one user."""

    def __init__(self, space, user, *, page=None, editable=False):
        super().__init__()
        self.space, self.user, self.page, self.editable = space, user, page, editable
        self._pages = None
        self._boards = {}
        self._files = None

    def _page_index(self):
        if self._pages is None:
            self._pages = {}
            for title, slug in Page.objects.filter(space=self.space).values_list("title", "slug"):
                self._pages.setdefault(slug, (title, slug))
                self._pages.setdefault(title.casefold(), (title, slug))
        return self._pages

    def page_link(self, target):
        index = self._page_index()
        found = index.get(target.casefold()) or index.get(target) or index.get(Page.slug_for(target))
        if found:
            title, slug = found
            return markup.Target(reverse("wiki-page", args=[self.space.public_id, slug]), title)
        if self.editable:
            query = {"title": target}
            if self.page is not None and self.page.pk:
                query["parent"] = self.page.slug
            url = reverse("wiki-page-new", args=[self.space.public_id]) + "?" + urlencode(query)
            return markup.Target(url, target, "missing", _("Pagina da creare"))
        return markup.Target("#", target, "missing", _("Pagina inesistente"))

    def _board(self, board_id):
        if board_id not in self._boards:
            board = Board.objects.filter(public_id=board_id).first()
            self._boards[board_id] = board if board is not None and board.role_for(self.user) else None
        return self._boards[board_id]

    def board_link(self, board_id, node_id):
        board = self._board(board_id)
        shown = f"board:{board_id}" + (f"#{node_id}" if node_id else "")
        if board is None:
            return markup.Target("#", shown, "broken", _("Lavagna inesistente o non accessibile"))
        url = reverse("board-editor", args=[board_id]) + (f"#node={quote(node_id)}" if node_id else "")
        if not node_id:
            return markup.Target(url, board.name)
        nodes = (board.data or {}).get("nodes") if isinstance(board.data, dict) else None
        node = next((n for n in nodes or [] if isinstance(n, dict) and n.get("id") == node_id), None)
        if node is None:
            return markup.Target(url, f"{board.name} · {node_id}", "broken", _("Il nodo non esiste più"))
        return markup.Target(url, f"{board.name} · {node.get('name') or node_id}", "node")

    def attachment_url(self, name):
        if self.page is None or not self.page.pk:
            return None
        if self._files is None:
            self._files = dict(Attachment.objects.filter(page=self.page).values_list("name", "pk"))
        pk = self._files.get(name)
        return reverse("wiki-file", args=[self.space.public_id, self.page.slug, pk]) if pk else None


def render_page_html(space, page, user, body=None, *, editable=False) -> str:
    return markup.to_html(page.body if body is None else body, PageContext(space, user, page=page, editable=editable))


def page_tree(space, current=None):
    """The pages of a space as nested dicts: {page, children, open, current}."""
    pages = list(Page.objects.filter(space=space).only("id", "title", "slug", "parent_id").order_by("title"))
    by_parent = {}
    ids = {p.pk for p in pages}
    for p in pages:
        by_parent.setdefault(p.parent_id if p.parent_id in ids else None, []).append(p)
    path = {a.pk for a in current.ancestors()} if current is not None else set()

    def build(parent_id, depth=0):
        if depth > 30:
            return []
        return [
            {"page": p, "children": build(p.pk, depth + 1), "current": current is not None and p.pk == current.pk, "open": p.pk in path}
            for p in by_parent.get(parent_id, [])
        ]

    return build(None)


def parent_choices(space, page=None):
    """Pages that can be the parent of `page` (all of them for a new page): not itself, not one of its descendants."""
    pages = list(Page.objects.filter(space=space).only("id", "title", "slug", "parent_id").order_by("title"))
    if page is None or not page.pk:
        return pages
    children = {}
    for p in pages:
        children.setdefault(p.parent_id, []).append(p.pk)
    banned, todo = {page.pk}, [page.pk]
    while todo:
        for child in children.get(todo.pop(), []):
            if child not in banned:
                banned.add(child)
                todo.append(child)
    return [p for p in pages if p.pk not in banned]


# ------------------------------------------------------------------------- spaces

@login_required
@with_csp
@require_http_methods(["GET", "POST"])
def space_list(request):
    if request.method == "POST":
        name = Board.clean_name(request.POST.get("name"))
        if not name:
            messages.error(request, _("Scrivi il nome dello spazio."))
            return redirect("wiki-home")
        space = Space.objects.create(owner=request.user, name=name, description=request.POST.get("description", "").strip()[:500])
        return redirect("wiki-space", space_id=space.public_id)

    spaces = list(
        Space.objects.visible_to(request.user).with_role(request.user).select_related("owner")
        .annotate(page_count=Count("pages", distinct=True), last_edit=Max("pages__updated_at"))
        .order_by("name")
    )
    for space in spaces:
        space.my_role = space.role_for(request.user)
        space.count_text = ngettext("{n} pagina", "{n} pagine", space.page_count).format(n=space.page_count)
    query = request.GET.get("q", "").strip()[:200]
    results = []
    if query:
        found = (
            Page.objects.filter(space__in=[s.pk for s in spaces])
            .filter(Q(title__icontains=query) | Q(body__icontains=query))
            .select_related("space").order_by("-updated_at")[:50]
        )
        results = [{"page": p, "excerpt": markup.plain_excerpt(p.body, query)} for p in found]
    results_text = ngettext("{n} risultato", "{n} risultati", len(results)).format(n=len(results))
    return render(request, "wiki/home.html", {"spaces": spaces, "query": query, "results": results, "results_text": results_text})


@login_required
@with_csp
@require_GET
def space_detail(request, space_id):
    space, role = accessible_space(request, space_id)
    recent = Page.objects.filter(space=space).select_related("updated_by").order_by("-updated_at")[:8]
    return render(request, "wiki/space.html", {
        "space": space, "role": role, "can_edit": can_edit(role), "tree": page_tree(space), "recent": recent,
    })


@login_required
@with_csp
@require_http_methods(["GET", "POST"])
def space_settings(request, space_id):
    space, role = accessible_space(request, space_id, need="owner")
    if request.method == "POST":
        name = Board.clean_name(request.POST.get("name"))
        if not name:
            messages.error(request, _("Scrivi il nome dello spazio."))
        else:
            space.name, space.description = name, request.POST.get("description", "").strip()[:500]
            space.save(update_fields=["name", "description"])
            messages.success(request, _("Spazio aggiornato."))
            return redirect("wiki-space", space_id=space.public_id)
    pages = space.pages.count()
    confirm = ngettext(
        "Eliminare «{name}» e la sua {n} pagina, con allegati e cronologia? L’operazione non si può annullare.",
        "Eliminare «{name}» e le sue {n} pagine, con allegati e cronologia? L’operazione non si può annullare.",
        pages,
    ).format(name=space.name, n=pages)
    return render(request, "wiki/space_settings.html", {"space": space, "role": role, "confirm_text": confirm})


@login_required
@require_POST
def space_delete(request, space_id):
    space, _role = accessible_space(request, space_id, need="owner")
    space.delete()
    messages.success(request, _("Spazio «{name}» eliminato.").format(name=space.name))
    return redirect("wiki-home")


@login_required
@with_csp
@require_http_methods(["GET", "POST"])
def space_share(request, space_id):
    space, role = accessible_space(request, space_id, need="owner")
    User = get_user_model()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "add":
            username = request.POST.get("username", "").strip()
            new_role = request.POST.get("role")
            user = User.objects.filter(**{User.USERNAME_FIELD: username}, is_active=True).first()
            if new_role not in BoardMember.Role.values:
                messages.error(request, _("Ruolo non valido."))
            elif user is None:
                messages.error(request, _("Utente «{username}» non trovato.").format(username=username))
            elif user.pk == space.owner_id:
                messages.error(request, _("Il proprietario ha già accesso completo."))
            else:
                SpaceMember.objects.update_or_create(space=space, user=user, defaults={"role": new_role})
                messages.success(request, _("Condivisa con {username}.").format(username=user.get_username()))
        elif action in ("remove", "change"):
            member = get_object_or_404(SpaceMember, space=space, pk=request.POST.get("member"))
            if action == "remove":
                member.delete()
                messages.success(request, _("Condivisione rimossa."))
            elif request.POST.get("role") in BoardMember.Role.values:
                member.role = request.POST["role"]
                member.save(update_fields=["role"])
                messages.success(request, _("Ruolo aggiornato."))
        return redirect("wiki-space-share", space_id=space.public_id)
    return render(request, "wiki/share.html", {
        "space": space, "role": role,
        "members": space.members.select_related("user").order_by("user__username"),
        "roles": BoardMember.Role.choices,
    })


# ------------------------------------------------------------------------- pages

def _parent_from(space, slug):
    return Page.objects.filter(space=space, slug=slug).first() if slug else None


def _board_prefill(request, user):
    """Title and text for a new page about a board or a node (from the board editor)."""
    board_id, node_id = request.GET.get("board", ""), request.GET.get("node", "")
    if not markup.BOARD_TARGET.match(f"board:{board_id}" + (f"#{node_id}" if node_id else "")):
        return "", ""
    board = Board.objects.filter(public_id=board_id).first()
    if board is None or not board.role_for(user):
        return "", ""
    title = board.name
    if node_id:
        nodes = (board.data or {}).get("nodes") if isinstance(board.data, dict) else None
        node = next((n for n in nodes or [] if isinstance(n, dict) and n.get("id") == node_id), None)
        if node is not None:
            title = node.get("name") or title
    target = f"board:{board_id}" + (f"#{node_id}" if node_id else "")
    return title, _("Riferimento: [[{target}]]").format(target=target) + "\n\n"


@login_required
@with_csp
@require_http_methods(["GET", "POST"])
def page_new(request, space_id):
    space, role = accessible_space(request, space_id, need="edit")
    if request.method == "POST":
        title = Page.clean_title(request.POST.get("title"))
        body = request.POST.get("body", "")[: Page.MAX_BODY]
        parent = _parent_from(space, request.POST.get("parent", ""))
        if not title:
            messages.error(request, _("Scrivi il titolo della pagina."))
            return render(request, "wiki/edit.html", _editor_context(space, role, None, title, body, parent, 0))
        page = Page.objects.create(space=space, title=title, slug=Page.free_slug(space, title), parent=parent, updated_by=request.user)
        page.space = space
        page.save_content(title=title, body=body, base_rev=0, author=request.user, parent=parent)
        return _after_save(request, page)

    title = Page.clean_title(request.GET.get("title", ""))
    body = ""
    from_board_title, from_board_body = _board_prefill(request, request.user)
    if from_board_body:
        title, body = title or from_board_title, from_board_body
    parent = _parent_from(space, request.GET.get("parent", ""))
    return render(request, "wiki/edit.html", _editor_context(space, role, None, title, body, parent, 0))


def _editor_context(space, role, page, title, body, parent, base_rev, **extra):
    return {
        "space": space, "role": role, "page": page, "title": title, "body": body,
        "parent": parent, "base_rev": base_rev, "parents": parent_choices(space, page),
        "attachments": list(page.attachments.defer("data")) if page is not None else [],
        "max_attachment_mb": max_attachment_bytes() // (1024 * 1024),
        **extra,
    }


@login_required
@with_csp
@require_GET
def page_detail(request, space_id, slug):
    space, role, page = accessible_page(request, space_id, slug)
    editable = can_edit(role)
    return render(request, "wiki/page.html", {
        "space": space, "role": role, "page": page, "can_edit": editable,
        "html": render_page_html(space, page, request.user, editable=editable),
        "tree": page_tree(space, page), "ancestors": page.ancestors(),
        "attachments": list(page.attachments.defer("data").select_related("uploaded_by")),
        "children": page.children.order_by("title"),
        "board_links": _board_links_of(page, request.user),
        "delete_text": _("Eliminare la pagina «{title}», con allegati e cronologia? Le sottopagine passano alla pagina superiore.").format(title=page.title),
    })


def _board_links_of(page, user):
    """The boards and nodes this page cites, with their state for this user."""
    ctx = PageContext(page.space, user, page=page)
    out = []
    for link in PageLink.objects.filter(page=page).order_by("board_id", "node_id"):
        target = ctx.board_link(link.board_id, link.node_id)
        out.append({"url": target.url, "label": target.label, "broken": "broken" in target.css, "title": target.title})
    return out


@login_required
@with_csp
@require_http_methods(["GET", "POST"])
def page_edit(request, space_id, slug):
    space, role, page = accessible_page(request, space_id, slug, need="edit")
    if request.method == "GET":
        return render(request, "wiki/edit.html", _editor_context(space, role, page, page.title, page.body, page.parent, page.rev))

    title = Page.clean_title(request.POST.get("title"))
    body = request.POST.get("body", "")[: Page.MAX_BODY]
    parent = _parent_from(space, request.POST.get("parent", ""))
    try:
        base_rev = int(request.POST.get("base_rev", ""))
    except ValueError:
        base_rev = -1
    if not title:
        messages.error(request, _("Scrivi il titolo della pagina."))
        return render(request, "wiki/edit.html", _editor_context(space, role, page, title, body, parent, base_rev))
    if not page.can_have_parent(parent):
        messages.error(request, _("Una pagina non può stare dentro sé stessa o dentro una sua sottopagina."))
        return render(request, "wiki/edit.html", _editor_context(space, role, page, title, body, parent, base_rev))
    try:
        page.save_content(title=title, body=body, base_rev=base_rev, author=request.user, parent=parent)
    except RevisionConflict:
        page.refresh_from_db()
        messages.error(request, _("Qualcun altro ha salvato la pagina mentre la modificavi. Il tuo testo è qui sotto, con le differenze: se salvi, diventa la nuova versione."))
        # The form now carries the current revision: having seen the differences, saving again is a choice.
        return render(request, "wiki/edit.html", _editor_context(
            space, role, page, title, body, parent, page.rev,
            conflict=True, diff=diff_lines(page.body, body),
        ))
    messages.success(request, _("Pagina salvata."))
    return _after_save(request, page)


def _after_save(request, page):
    if request.POST.get("action") == "continue":
        return redirect("wiki-page-edit", space_id=page.space.public_id, slug=page.slug)
    return redirect(page_url(page))


@login_required
@require_POST
def page_delete(request, space_id, slug):
    space, _role, page = accessible_page(request, space_id, slug, need="edit")
    Page.objects.filter(parent=page).update(parent=page.parent)
    page.delete()
    space.touch()
    messages.success(request, _("Pagina «{title}» eliminata.").format(title=page.title))
    if page.parent is not None:
        page.parent.space = space
        return redirect(page_url(page.parent))
    return redirect("wiki-space", space_id=space.public_id)


@login_required
@require_POST
def preview(request, space_id):
    """HTML of a text being edited (the editor preview)."""
    space, role = accessible_space(request, space_id, need="edit")
    page = Page.objects.filter(space=space, slug=request.POST.get("page", "")).first() if request.POST.get("page") else None
    body = request.POST.get("body", "")[: Page.MAX_BODY]
    html = markup.to_html(body, PageContext(space, request.user, page=page, editable=True))
    return JsonResponse({"html": html})


# ------------------------------------------------------------------------- history

def diff_lines(old: str, new: str) -> list[tuple[str, str]]:
    """[(kind, line)] with kind '+', '-', ' ' or '@' (hunk header); empty if the texts are equal."""
    out = []
    for line in difflib.unified_diff((old or "").splitlines(), (new or "").splitlines(), lineterm="", n=3):
        if line.startswith(("---", "+++")):
            continue
        out.append((line[:1] if line[:1] in "+-@" else " ", line[1:] if line[:1] in "+- " else line))
    return out


@login_required
@with_csp
@require_GET
def page_history(request, space_id, slug):
    space, role, page = accessible_page(request, space_id, slug)
    versions = list(page.versions.select_related("author")[:PageVersion.KEEP])
    return render(request, "wiki/history.html", {"space": space, "role": role, "page": page, "versions": versions, "can_edit": can_edit(role)})


@login_required
@with_csp
@require_GET
def version_detail(request, space_id, slug, version_id):
    space, role, page = accessible_page(request, space_id, slug)
    version = get_object_or_404(PageVersion.objects.select_related("author"), page=page, pk=version_id)
    return render(request, "wiki/version.html", {
        "space": space, "role": role, "page": page, "version": version, "can_edit": can_edit(role),
        "html": render_page_html(space, page, request.user, body=version.body),
        "diff": diff_lines(version.body, page.body), "title_changed": version.title != page.title,
        "is_current": version.rev == page.rev,
    })


@login_required
@require_POST
def version_restore(request, space_id, slug, version_id):
    space, _role, page = accessible_page(request, space_id, slug, need="edit")
    version = get_object_or_404(PageVersion, page=page, pk=version_id)
    label = _("Ripristino di r{rev}").format(rev=version.rev)
    page.save_content(title=version.title, body=version.body, base_rev=page.rev, author=request.user, parent=page.parent, label=label)
    messages.success(request, _("Ripristinata la versione r{rev}.").format(rev=version.rev))
    return redirect(page_url(page))


# ------------------------------------------------------------------------- attachments

def _file_json(space, page, attachment):
    url = reverse("wiki-file", args=[space.public_id, page.slug, attachment.pk])
    target = "file:" + quote(attachment.name)
    snippet = f"![{attachment.name}]({target})" if attachment.is_image else f"[{attachment.name}]({target})"
    return {"id": attachment.pk, "name": attachment.name, "url": url, "markdown": snippet, "size": attachment.size, "image": attachment.is_image}


@login_required
@require_POST
def attachment_upload(request, space_id, slug):
    space, _role, page = accessible_page(request, space_id, slug, need="edit")
    uploads = request.FILES.getlist("file")
    limit = max_attachment_bytes()
    saved, problems = [], []
    for upload in uploads:
        if upload.size > limit:
            problems.append(_("«{name}» è troppo grande (massimo {mb} MB).").format(name=upload.name[:120], mb=limit // (1024 * 1024)))
            continue
        data = upload.read()
        name = Attachment.free_name(page, Attachment.clean_name(upload.name))
        saved.append(Attachment.objects.create(
            page=page, name=name, content_type=Attachment.detect_type(name, data), size=len(data), data=data, uploaded_by=request.user,
        ))
    if not uploads:
        problems.append(_("Scegli almeno un file da caricare."))
    if is_fetch(request):
        status = 200 if saved or not problems else 400
        return JsonResponse({"files": [_file_json(space, page, a) for a in saved], "problems": problems}, status=status)
    for problem in problems:
        messages.error(request, problem)
    if saved:
        messages.success(request, ngettext("Caricato {n} allegato.", "Caricati {n} allegati.", len(saved)).format(n=len(saved)))
    return redirect(page_url(page) + "#attachments")


@login_required
@require_GET
def attachment_get(request, space_id, slug, file_id):
    _space, _role, page = accessible_page(request, space_id, slug)
    attachment = get_object_or_404(Attachment, page=page, pk=file_id)
    content_type = attachment.content_type if attachment.inline else "application/octet-stream"
    response = HttpResponse(bytes(attachment.data), content_type=content_type)
    disposition = "inline" if attachment.inline else "attachment"
    response["Content-Disposition"] = f"{disposition}; filename*=UTF-8''{quote(attachment.name)}"
    response["Cache-Control"] = "private, max-age=3600"
    if attachment.is_image:
        response["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
    return response


@login_required
@require_POST
def attachment_delete(request, space_id, slug, file_id):
    space, _role, page = accessible_page(request, space_id, slug, need="edit")
    attachment = get_object_or_404(Attachment, page=page, pk=file_id)
    attachment.delete()
    if is_fetch(request):
        return HttpResponse(status=204)
    messages.success(request, _("Allegato «{name}» eliminato.").format(name=attachment.name))
    return redirect(page_url(page) + "#attachments")


# ------------------------------------------------------------------------- boards

@login_required
@with_csp
@require_GET
def new_from_board(request):
    """From the board editor: choose the space where the page about a board (or node) goes."""
    board_id, node_id = request.GET.get("board", ""), request.GET.get("node", "")
    spaces = [s for s in Space.objects.visible_to(request.user).with_role(request.user).order_by("name") if can_edit(s.role_for(request.user))]
    chosen = request.GET.get("space")
    if chosen:
        space = next((s for s in spaces if s.public_id == chosen), None)
        if space is None:
            raise Http404
        query = {key: value for key, value in (("board", board_id), ("node", node_id)) if value}
        return redirect(reverse("wiki-page-new", args=[space.public_id]) + "?" + urlencode(query))
    board = Board.objects.filter(public_id=board_id).first()
    if board is None or not board.role_for(request.user):
        raise Http404
    if len(spaces) == 1:
        query = {key: value for key, value in (("board", board_id), ("node", node_id)) if value}
        return redirect(reverse("wiki-page-new", args=[spaces[0].public_id]) + "?" + urlencode(query))
    return render(request, "wiki/new_from_board.html", {"spaces": spaces, "board": board, "board_id": board_id, "node_id": node_id})


@login_required
@require_GET
def board_pages(request, board_id):
    """JSON: the pages (visible to the user) that cite this board, and which node. For the board inspector."""
    board = Board.objects.filter(public_id=board_id).first()
    if board is None or not board.role_for(request.user):
        return JsonResponse({"detail": {"code": "not_found", "message": _("Lavagna non trovata.")}}, status=404)
    visible = Space.objects.visible_to(request.user).values("pk")
    links = (
        PageLink.objects.filter(board_id=board_id, page__space__in=visible)
        .select_related("page__space").order_by("page__title")
    )
    pages = [
        {"title": link.page.title, "space": link.page.space.name, "url": reverse("wiki-page", args=[link.page.space.public_id, link.page.slug]), "node": link.node_id}
        for link in links
    ]
    can_write = Space.objects.visible_to(request.user).filter(Q(owner=request.user) | Q(members__user=request.user, members__role="editor")).exists()
    return JsonResponse({"pages": pages, "new_url": reverse("wiki-new-from-board"), "can_create": can_write})


@login_required
@require_GET
def link_boards(request):
    """JSON: the boards the user can open, for the link suggestions of the editor ([[board:…]])."""
    boards = Board.objects.visible_to(request.user).only("public_id", "name", "kind").order_by("name")
    return JsonResponse({"boards": [{"id": b.public_id, "name": b.name, "kind": b.kind} for b in boards]})


def _type_label(node_type: str) -> str:
    entry = NODE_TYPES.get(node_type)
    if entry is None:
        return node_type
    return entry[2] if (get_language() or "").startswith("en") else entry[1]


@login_required
@require_GET
def link_nodes(request, board_id):
    """JSON: the nodes of a board, for the link suggestions of the editor ([[board:ID#…]])."""
    board = Board.objects.filter(public_id=board_id).first()
    if board is None or not board.role_for(request.user):
        return JsonResponse({"detail": {"code": "not_found", "message": _("Lavagna non trovata.")}}, status=404)
    nodes = (board.data or {}).get("nodes") if isinstance(board.data, dict) else None
    found = []
    for node in nodes or []:
        if not isinstance(node, dict) or not markup.NODE_ID.match(str(node.get("id") or "")):
            continue
        fields = node.get("fields") if isinstance(node.get("fields"), dict) else {}
        found.append({
            "id": str(node["id"]),
            "name": str(node.get("name") or ""),
            "type": _type_label(str(node.get("type") or "")),
            "ip": str(fields.get("ip") or ""),
        })
    found.sort(key=lambda n: (n["name"] or "\uffff").casefold())
    return JsonResponse({"board": {"id": board.public_id, "name": board.name}, "nodes": found})
