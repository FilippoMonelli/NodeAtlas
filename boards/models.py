import secrets
from datetime import timedelta

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models, transaction
from django.db.models import F, OuterRef, Q, Subquery, Value
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .signals import board_saved


def new_public_id() -> str:
    return secrets.token_hex(5)


class RevisionConflict(Exception):
    """The board was saved by someone else after the client read it."""

    def __init__(self, current_rev: int):
        super().__init__(f"revision conflict, current rev is {current_rev}")
        self.current_rev = current_rev


class BoardQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Boards the user owns or that have been shared with them."""
        if not user.is_authenticated:
            return self.none()
        return self.filter(Q(owner=user) | Q(members__user=user)).distinct()

    def with_role(self, user):
        """Adds the user's share role (`member_role`): role_for() then answers without a query per board."""
        roles = BoardMember.objects.filter(board=OuterRef("pk"), user_id=user.pk).values("role")[:1]
        return self.annotate(member_role=Subquery(roles), member_role_user=Value(user.pk))


class Board(models.Model):
    class Kind(models.TextChoices):
        BACKUP = "backup", gettext_lazy("Schema dei backup")
        NETWORK = "network", gettext_lazy("Schema di rete")

    public_id = models.CharField(
        gettext_lazy("identificativo"), max_length=32, unique=True, default=new_public_id, editable=False,
        validators=[RegexValidator(r"^[a-z0-9][a-z0-9_-]{0,31}$")],
    )
    name = models.CharField(gettext_lazy("nome"), max_length=200, default="Nuova lavagna")
    kind = models.CharField(gettext_lazy("tipo"), max_length=10, choices=Kind.choices, default=Kind.BACKUP)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("proprietario"), on_delete=models.PROTECT, related_name="owned_boards",
    )
    data = models.JSONField(gettext_lazy("contenuto"), default=dict, blank=True)
    rev = models.PositiveIntegerField(gettext_lazy("revisione"), default=0, editable=False)
    created_at = models.DateTimeField(gettext_lazy("creata il"), auto_now_add=True)
    updated_at = models.DateTimeField(gettext_lazy("modificata il"), default=timezone.now, editable=False)

    objects = BoardQuerySet.as_manager()

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = gettext_lazy("lavagna")
        verbose_name_plural = gettext_lazy("lavagne")

    def __str__(self):
        return self.name

    def role_for(self, user) -> str | None:
        """'owner', 'editor', 'viewer', or None if the user has no access."""
        if not user.is_authenticated:
            return None
        if self.owner_id == user.pk:
            return "owner"
        if getattr(self, "member_role_user", None) == user.pk:  # loaded with BoardQuerySet.with_role(user)
            return self.member_role
        return self.members.filter(user=user).values_list("role", flat=True).first()

    @staticmethod
    def can_edit(role: str | None) -> bool:
        return role in ("owner", "editor")

    @staticmethod
    def allows(role: str | None, need: str | None = None) -> bool:
        """Whether `role` is enough: any access (need=None), 'edit' or 'owner'."""
        if role is None:
            return False
        if need == "owner":
            return role == "owner"
        if need == "edit":
            return Board.can_edit(role)
        return True

    @staticmethod
    def clean_name(value, default: str = "") -> str:
        """A name as stored: a trimmed string of at most 200 characters, `default` when empty."""
        return (value.strip() if isinstance(value, str) else "")[:200] or default

    @classmethod
    def new(cls, owner, name, kind) -> "Board":
        """A new empty board ("Nuova lavagna" when the name is empty)."""
        return cls.objects.create(owner=owner, name=cls.clean_name(name, _("Nuova lavagna")), kind=kind)

    def save_content(self, data: dict, base_rev: int, *, force: bool = False, author=None, label: str = "",
                     origin: str = "") -> int:
        """
        Saves the content only if `base_rev` is still the current revision
        (or if `force`). Returns the new revision. Every save also goes into
        the history (see BoardVersion.record) and is announced with the `board_saved` signal (the inventory
        follows it); `origin` tells the listeners where new nodes come from ("imported").
        """
        name = self.clean_name(data.get("name"), self.name)
        with transaction.atomic():
            matching = Board.objects.filter(pk=self.pk)
            if not force:
                matching = matching.filter(rev=base_rev)
            changed = matching.update(data=data, name=name, rev=F("rev") + 1, updated_at=timezone.now())
            current = Board.objects.values_list("rev", flat=True).get(pk=self.pk)
            if not changed:
                raise RevisionConflict(current)
            BoardLink.sync(self, data)
            BoardVersion.record(self, data, name, current, author, label)
            self.rev, self.name, self.data = current, name, data
            board_saved.send(sender=Board, board=self, data=data, origin=origin, author=author)
        self.refresh_from_db()
        return current


class BoardMember(models.Model):
    class Role(models.TextChoices):
        VIEWER = "viewer", gettext_lazy("Sola lettura")
        EDITOR = "editor", gettext_lazy("Modifica")

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="board_memberships")
    role = models.CharField("ruolo", max_length=10, choices=Role.choices, default=Role.VIEWER)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["board", "user"], name="unique_member_per_board")]
        verbose_name = gettext_lazy("condivisione")
        verbose_name_plural = gettext_lazy("condivisioni")

    def __str__(self):
        return f"{self.user} → {self.board} ({self.get_role_display()})"


class BoardVersion(models.Model):
    """
    History of a board. The editor saves every few seconds: to avoid filling the
    history, saves by the same author within COALESCE_MINUTES update the
    latest version instead of creating a new one. The last KEEP versions are kept.
    """

    COALESCE_MINUTES = 10
    KEEP = 200

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="versions")
    rev = models.PositiveIntegerField(gettext_lazy("revisione"))
    name = models.CharField(gettext_lazy("nome"), max_length=200)
    data = models.JSONField(gettext_lazy("contenuto"), default=dict)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("autore"), null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    label = models.CharField(gettext_lazy("nota"), max_length=100, blank=True)
    created_at = models.DateTimeField(gettext_lazy("creata il"), default=timezone.now)
    updated_at = models.DateTimeField(gettext_lazy("ultimo salvataggio"), default=timezone.now)

    class Meta:
        ordering = ["-id"]
        verbose_name = gettext_lazy("versione")
        verbose_name_plural = gettext_lazy("versioni")

    def __str__(self):
        return f"{self.board} · r{self.rev}"

    @classmethod
    def record(cls, board, data, name, rev, author, label=""):
        now = timezone.now()
        last = cls.objects.filter(board=board).first()
        if (
            # same author, same label (usually none) and recent: one version. Updates arriving from a parent or a
            # sub-project at every autosave share the label "Updated from …" and merge the same way.
            last and last.label == label and author is not None and last.author_id == author.pk
            and now - last.updated_at < timedelta(minutes=cls.COALESCE_MINUTES)
        ):
            last.data, last.name, last.rev, last.updated_at = data, name, rev, now
            last.save(update_fields=["data", "name", "rev", "updated_at"])
            return last
        version = cls.objects.create(
            board=board, rev=rev, name=name, data=data, author=author, label=label, created_at=now, updated_at=now,
        )
        stale = list(cls.objects.filter(board=board).values_list("pk", flat=True)[cls.KEEP:])
        if stale:
            cls.objects.filter(pk__in=stale).delete()
        return version


SUBPROJECT = "subproject"


class BoardLink(models.Model):
    """
    Hierarchy between boards: a "sub-project" node on board `parent` points to board `child`.
    The drawing (JSON) says where the node is; this table holds the structure: a board has at
    most one parent (OneToOne) and there are no cycles. It updates itself on every save.
    """

    parent = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="child_links")
    child = models.OneToOneField(Board, on_delete=models.CASCADE, related_name="parent_link")
    node_id = models.CharField(gettext_lazy("nodo"), max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["parent", "node_id"], name="unique_subproject_node")]
        verbose_name = gettext_lazy("sotto-progetto")
        verbose_name_plural = gettext_lazy("sotto-progetti")

    def __str__(self):
        return f"{self.parent} › {self.child}"

    # -- reading the references in the drawing ------------------------------------------

    @staticmethod
    def references(data) -> list[tuple[str, str]]:
        """[(node id, child board id)] of the sub-project nodes that point to one."""
        out = []
        for node in (data or {}).get("nodes") or []:
            if not isinstance(node, dict) or node.get("type") != SUBPROJECT:
                continue
            sub = node.get("sub")
            target = sub.get("board") if isinstance(sub, dict) else None
            if isinstance(target, str) and target and isinstance(node.get("id"), str):
                out.append((node["id"], target))
        return out

    # -- structure ------------------------------------------------------------------

    @staticmethod
    def ancestor_links(board):
        """Links from the direct parent up to the root (the first one is the closest)."""
        chain, seen = [], {board.pk}
        link = BoardLink.objects.select_related("parent").filter(child=board).first()
        while link and link.parent_id not in seen:
            chain.append(link)
            seen.add(link.parent_id)
            link = BoardLink.objects.select_related("parent").filter(child=link.parent).first()
        return chain

    @classmethod
    def ancestor_ids(cls, board) -> set[int]:
        return {link.parent_id for link in cls.ancestor_links(board)}

    @classmethod
    def checker(cls, parent, targets, user):
        """
        (existing child boards by id, problem). problem(child id, node id) says why that child cannot become a
        sub-project of `parent` at that node (None if it is fine, or if the board no longer exists). Boards, links
        and ancestors are read once for all `targets`: the editor saves every few seconds.
        """
        children = {b.public_id: b for b in Board.objects.with_role(user).filter(public_id__in=set(targets))}
        links = {link.child_id: link for link in cls.objects.filter(child__in=children.values())} if children else {}
        ancestors = cls.ancestor_ids(parent) if children else set()

        def problem(target, node_id) -> str | None:
            child = children.get(target)
            if child is None:
                return None  # deleted board: the node stays, shown as "broken"
            existing = links.get(child.pk)
            if existing and existing.parent_id == parent.pk and existing.node_id == node_id:
                return None  # already like this: access is not checked again
            if child.role_for(user) is None:
                return _("Non hai accesso alla lavagna «{id}».").format(id=child.public_id)
            if child.pk == parent.pk or child.pk in ancestors:
                return _("«{name}» contiene questa lavagna: sarebbe un ciclo.").format(name=child.name)
            if existing:
                return _("«{name}» è già un sotto-progetto di un'altra lavagna.").format(name=child.name)
            return None

        return children, problem

    @classmethod
    def validate(cls, parent, data, user) -> str | None:
        """Error message if the references in the data break the rules (save refused)."""
        references = cls.references(data)
        _children, problem = cls.checker(parent, [target for _node, target in references], user)
        seen = set()
        for node_id, target in references:
            if target in seen:
                return _("Una lavagna può essere sotto-progetto in un solo nodo.")
            seen.add(target)
            message = problem(target, node_id)
            if message:
                return message
        return None

    @classmethod
    def sanitize(cls, parent, data, user):
        """Copy of the data without the references that would not be valid (restoring an old version)."""
        clean = dict(data or {})

        def linked(node):
            return isinstance(node, dict) and node.get("type") == SUBPROJECT and isinstance(node.get("sub"), dict)

        source = clean.get("nodes") or []
        targets = [node["sub"].get("board") for node in source if linked(node)]
        children, problem = cls.checker(parent, [t for t in targets if isinstance(t, str)], user)
        nodes = []
        used = set()
        for node in source:
            if linked(node):
                target = node["sub"].get("board")
                exists = isinstance(target, str) and target in children
                if exists and (target in used or problem(target, node.get("id")) is not None):
                    node = {key: value for key, value in node.items() if key != "sub"}
                else:
                    used.add(target)
            nodes.append(node)
        clean["nodes"] = nodes
        return clean

    @classmethod
    def sync(cls, parent, data):
        """Aligns the table with the nodes of the drawing just saved."""
        references = cls.references(data)
        pks = dict(Board.objects.filter(public_id__in={t for _n, t in references}).values_list("public_id", "pk"))
        wanted = {}
        for node_id, target in references:
            child_pk = pks.get(target)
            if child_pk and child_pk != parent.pk and child_pk not in wanted:
                wanted[child_pk] = node_id
        cls.objects.filter(parent=parent).exclude(child_id__in=wanted).delete()
        current = {link.child_id: link for link in cls.objects.filter(child_id__in=wanted)} if wanted else {}
        for child_pk, node_id in wanted.items():
            link = current.get(child_pk)
            if link is None:
                cls.objects.create(child_id=child_pk, parent=parent, node_id=node_id)
            elif link.parent_id != parent.pk or link.node_id != node_id:
                link.parent, link.node_id = parent, node_id
                link.save(update_fields=["parent", "node_id"])


class UserProfile(models.Model):
    """
    User preferences and details: interface language and theme (empty = automatic), contact details and
    profile picture. First name, last name and email stay on Django's User model.
    """

    LANGUAGES = [("", gettext_lazy("Automatica (lingua del browser)")), ("it", "Italiano"), ("en", "English")]
    THEMES = [("", gettext_lazy("Automatico (come il sistema)")), ("light", gettext_lazy("Chiaro")), ("dark", gettext_lazy("Scuro"))]
    # The picture lives in the database (small, already scaled down by the browser): it ends up in pg_dump
    # backups and no upload folder is needed. Only raster formats are accepted, never SVG.
    AVATAR_MAX_BYTES = 1024 * 1024
    AVATAR_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif")

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    language = models.CharField(gettext_lazy("lingua"), max_length=5, blank=True, default="", choices=LANGUAGES)
    theme = models.CharField(gettext_lazy("tema"), max_length=8, blank=True, default="", choices=THEMES)
    phone = models.CharField(gettext_lazy("telefono"), max_length=40, blank=True, default="")
    job_title = models.CharField(gettext_lazy("ruolo o mansione"), max_length=120, blank=True, default="")
    avatar = models.BinaryField(gettext_lazy("immagine del profilo"), blank=True, default=b"", editable=False)
    avatar_type = models.CharField(max_length=20, blank=True, default="", editable=False)
    avatar_updated = models.DateTimeField(null=True, blank=True, editable=False)
    # Board list: view mode and kinds shown (even all off: empty list).
    BOARD_VIEWS = [("list", gettext_lazy("Elenco")), ("grid", gettext_lazy("Griglia"))]
    board_view = models.CharField(gettext_lazy("vista delle lavagne"), max_length=4, default="list", choices=BOARD_VIEWS)
    show_backup = models.BooleanField(gettext_lazy("mostra gli schemi dei backup"), default=True)
    show_network = models.BooleanField(gettext_lazy("mostra gli schemi di rete"), default=True)

    class Meta:
        verbose_name = gettext_lazy("profilo")
        verbose_name_plural = gettext_lazy("profili")

    def __str__(self):
        return str(self.user)

    @classmethod
    def of_request(cls, request):
        """
        The signed-in user's profile (None if there is none yet), read once per request: the language middleware,
        the page context and some views all need it. Without the picture bytes, which only one view returns.
        """
        if not hasattr(request, "_profile"):
            user = getattr(request, "user", None)
            authenticated = getattr(user, "is_authenticated", False)
            request._profile = cls.objects.filter(user=user).defer("avatar").first() if authenticated else None
        return request._profile

    @staticmethod
    def sniff_image(data: bytes) -> str:
        """The picture type read from the first bytes ('' if it is not an allowed format)."""
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if data.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        return ""

    def set_avatar(self, data: bytes):
        self.avatar = data
        self.avatar_type = self.sniff_image(data) if data else ""
        self.avatar_updated = timezone.now()


class LDAPSettings(models.Model):
    """
    Active Directory / LDAP sign-in configuration, editable from the admin panel.
    A single row. If it exists, it applies instead of the LDAP_* variables in the .env file (which stay the
    starting point until something is saved from the panel); "enabled" off disables LDAP even if .env sets it.
    The service account password is encrypted (see boards/crypto.py).
    """

    enabled = models.BooleanField(gettext_lazy("accesso LDAP attivo"), default=True)
    server_uri = models.CharField(gettext_lazy("indirizzo del server"), max_length=300, blank=True, default="")
    bind_dn = models.CharField(gettext_lazy("account di servizio (DN)"), max_length=300, blank=True, default="")
    bind_password_enc = models.TextField(blank=True, default="", editable=False)
    search_base = models.CharField(gettext_lazy("base di ricerca"), max_length=300, blank=True, default="")
    user_filter = models.CharField(gettext_lazy("filtro utente"), max_length=500, blank=True, default="")
    username_attr = models.CharField(gettext_lazy("attributo del nome utente"), max_length=60, blank=True, default="")
    start_tls = models.BooleanField(gettext_lazy("StartTLS"), default=False)
    verify_tls = models.BooleanField(gettext_lazy("verifica il certificato"), default=True)
    ca_certs_file = models.CharField(gettext_lazy("file dei certificati CA"), max_length=300, blank=True, default="")
    require_group = models.CharField(gettext_lazy("gruppo richiesto (DN)"), max_length=300, blank=True, default="")
    group_filter = models.CharField(gettext_lazy("filtro del gruppo"), max_length=500, blank=True, default="")
    create_users = models.BooleanField(gettext_lazy("crea gli utenti al primo accesso"), default=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = gettext_lazy("configurazione LDAP / Active Directory")
        verbose_name_plural = gettext_lazy("configurazione LDAP / Active Directory")

    def __str__(self):
        return str(self._meta.verbose_name)

    def save(self, *args, **kwargs):
        self.pk = 1  # a single configuration
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return cls.objects.filter(pk=1).first()


