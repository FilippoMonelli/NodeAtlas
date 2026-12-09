"""
Documentation: spaces (shared like boards) that hold pages written in Markdown, with history,
attachments and links to boards and nodes.
"""

from datetime import timedelta

from django.conf import settings
from django.db import models, transaction
from django.db.models import F, OuterRef, Q, Subquery, Value
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from boards.models import Board, BoardMember, RevisionConflict, new_public_id


class SpaceQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Spaces the user owns or that have been shared with them."""
        if not user.is_authenticated:
            return self.none()
        return self.filter(Q(owner=user) | Q(members__user=user)).distinct()

    def with_role(self, user):
        """Adds the user's share role: role_for() then answers without a query per space."""
        roles = SpaceMember.objects.filter(space=OuterRef("pk"), user_id=user.pk).values("role")[:1]
        return self.annotate(member_role=Subquery(roles), member_role_user=Value(user.pk))


class Space(models.Model):
    """A group of pages with its own owner and sharing, like a board."""

    public_id = models.CharField(gettext_lazy("identificativo"), max_length=32, unique=True, default=new_public_id, editable=False)
    name = models.CharField(gettext_lazy("nome"), max_length=200)
    description = models.CharField(gettext_lazy("descrizione"), max_length=500, blank=True, default="")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("proprietario"), on_delete=models.PROTECT, related_name="owned_spaces",
    )
    created_at = models.DateTimeField(gettext_lazy("creato il"), auto_now_add=True)
    updated_at = models.DateTimeField(gettext_lazy("modificato il"), default=timezone.now)

    objects = SpaceQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        verbose_name = gettext_lazy("spazio di documentazione")
        verbose_name_plural = gettext_lazy("spazi di documentazione")

    def __str__(self):
        return self.name

    def role_for(self, user) -> str | None:
        """'owner', 'editor', 'viewer', or None if the user has no access."""
        if not user.is_authenticated:
            return None
        if self.owner_id == user.pk:
            return "owner"
        if getattr(self, "member_role_user", None) == user.pk:
            return self.member_role
        return self.members.filter(user=user).values_list("role", flat=True).first()

    def touch(self):
        Space.objects.filter(pk=self.pk).update(updated_at=timezone.now())


class SpaceMember(models.Model):
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="space_memberships")
    role = models.CharField(gettext_lazy("ruolo"), max_length=10, choices=BoardMember.Role.choices, default=BoardMember.Role.VIEWER)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["space", "user"], name="unique_member_per_space")]
        verbose_name = gettext_lazy("condivisione")
        verbose_name_plural = gettext_lazy("condivisioni")

    def __str__(self):
        return f"{self.user} → {self.space} ({self.get_role_display()})"


# Who may do what: the same rules as boards.
allows = Board.allows
can_edit = Board.can_edit


class Page(models.Model):
    """
    A page of a space. Pages form a tree (parent); the slug is the address and does not change when the
    title changes, so links keep working.
    """

    MAX_BODY = 1024 * 1024  # characters

    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name="pages")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children")
    title = models.CharField(gettext_lazy("titolo"), max_length=200)
    slug = models.SlugField(gettext_lazy("indirizzo"), max_length=120)
    body = models.TextField(gettext_lazy("testo"), blank=True, default="")
    rev = models.PositiveIntegerField(gettext_lazy("revisione"), default=0, editable=False)
    created_at = models.DateTimeField(gettext_lazy("creata il"), auto_now_add=True)
    updated_at = models.DateTimeField(gettext_lazy("modificata il"), default=timezone.now)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("modificata da"), null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )

    class Meta:
        ordering = ["title"]
        constraints = [models.UniqueConstraint(fields=["space", "slug"], name="unique_page_slug_per_space")]
        verbose_name = gettext_lazy("pagina")
        verbose_name_plural = gettext_lazy("pagine")

    def __str__(self):
        return self.title

    @staticmethod
    def clean_title(value) -> str:
        return (value.strip() if isinstance(value, str) else "")[:200]

    @staticmethod
    def slug_for(title: str) -> str:
        return slugify(title)[:100] or "page"

    @classmethod
    def free_slug(cls, space, title: str) -> str:
        base = cls.slug_for(title)
        taken = set(cls.objects.filter(space=space, slug__startswith=base).values_list("slug", flat=True))
        if base not in taken:
            return base
        n = 2
        while f"{base}-{n}" in taken:
            n += 1
        return f"{base}-{n}"

    def ancestors(self) -> list["Page"]:
        """From the root down to the direct parent (cycles are refused on save, the guard is a safety net)."""
        chain, seen, page = [], {self.pk}, self.parent
        while page is not None and page.pk not in seen:
            chain.append(page)
            seen.add(page.pk)
            page = page.parent
        return list(reversed(chain))

    def can_have_parent(self, parent) -> bool:
        if parent is None:
            return True
        if parent.space_id != self.space_id or parent.pk == self.pk:
            return False
        return self.pk not in {p.pk for p in parent.ancestors()}

    def save_content(self, *, title: str, body: str, base_rev: int, author=None, parent=None, label: str = "") -> int:
        """
        Saves title, text and parent only if `base_rev` is still the current revision.
        Returns the new revision; every save also goes into the history and updates the links to the boards.
        """
        from .markup import references

        now = timezone.now()
        with transaction.atomic():
            changed = Page.objects.filter(pk=self.pk, rev=base_rev).update(
                title=title, body=body, parent=parent, rev=F("rev") + 1, updated_at=now, updated_by=author,
            )
            current = Page.objects.values_list("rev", flat=True).get(pk=self.pk)
            if not changed:
                raise RevisionConflict(current)
            PageVersion.record(self, title, body, current, author, label)
            PageLink.sync(self, references(body))
            self.space.touch()
        self.refresh_from_db()
        return current


class PageVersion(models.Model):
    """History of a page. As for boards, saves by the same author within a few minutes update one version."""

    COALESCE_MINUTES = 10
    KEEP = 200

    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="versions")
    rev = models.PositiveIntegerField(gettext_lazy("revisione"))
    title = models.CharField(gettext_lazy("titolo"), max_length=200)
    body = models.TextField(gettext_lazy("testo"), blank=True, default="")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("autore"), null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    label = models.CharField(gettext_lazy("nota"), max_length=100, blank=True)
    created_at = models.DateTimeField(gettext_lazy("creata il"), default=timezone.now)
    updated_at = models.DateTimeField(gettext_lazy("ultimo salvataggio"), default=timezone.now)

    class Meta:
        ordering = ["-id"]
        verbose_name = gettext_lazy("versione della pagina")
        verbose_name_plural = gettext_lazy("versioni delle pagine")

    def __str__(self):
        return f"{self.page} · r{self.rev}"

    @classmethod
    def record(cls, page, title, body, rev, author, label=""):
        now = timezone.now()
        last = cls.objects.filter(page=page).first()
        if (
            last and not label and not last.label and author is not None and last.author_id == author.pk
            and now - last.updated_at < timedelta(minutes=cls.COALESCE_MINUTES)
        ):
            last.title, last.body, last.rev, last.updated_at = title, body, rev, now
            last.save(update_fields=["title", "body", "rev", "updated_at"])
            return last
        version = cls.objects.create(page=page, rev=rev, title=title, body=body, author=author, label=label, created_at=now, updated_at=now)
        stale = list(cls.objects.filter(page=page).values_list("pk", flat=True)[cls.KEEP:])
        if stale:
            cls.objects.filter(pk__in=stale).delete()
        return version


class Attachment(models.Model):
    """
    A file attached to a page (screenshot, manual, configuration). It lives in the database like the profile
    pictures: it ends up in the pg_dump backups and no upload folder is needed.
    """

    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="attachments")
    name = models.CharField(gettext_lazy("nome"), max_length=200)
    content_type = models.CharField(gettext_lazy("tipo"), max_length=100)
    size = models.PositiveBigIntegerField(gettext_lazy("dimensione"))
    data = models.BinaryField(editable=False)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("caricato da"), null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    created_at = models.DateTimeField(gettext_lazy("caricato il"), default=timezone.now)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["page", "name"], name="unique_attachment_name_per_page")]
        verbose_name = gettext_lazy("allegato")
        verbose_name_plural = gettext_lazy("allegati")

    def __str__(self):
        return self.name

    # Types shown in the browser; every other file is downloaded. Never SVG or HTML: they could run scripts.
    IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif")
    INLINE_TYPES = (*IMAGE_TYPES, "application/pdf")

    @property
    def is_image(self) -> bool:
        return self.content_type in self.IMAGE_TYPES

    @property
    def inline(self) -> bool:
        return self.content_type in self.INLINE_TYPES

    @classmethod
    def detect_type(cls, name: str, data: bytes) -> str:
        """Images and PDF are recognised from their bytes, not from the name; the rest from the extension."""
        import mimetypes

        from boards.models import UserProfile

        sniffed = UserProfile.sniff_image(data)
        if sniffed:
            return sniffed
        if data.startswith(b"%PDF-"):
            return "application/pdf"
        guessed = mimetypes.guess_type(name)[0] or "application/octet-stream"
        # A name like "x.png" with other bytes inside, or "x.pdf" that is not a PDF: just a file to download.
        return "application/octet-stream" if guessed in cls.INLINE_TYPES else guessed[:100]

    @staticmethod
    def clean_name(value: str) -> str:
        """A file name without folders or control characters, at most 200 characters."""
        name = str(value or "").replace("\\", "/").rsplit("/", 1)[-1]
        name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*').strip(" .")
        if len(name) > 200:
            stem, dot, ext = name.rpartition(".")
            name = (stem[: 200 - len(ext) - 1] + dot + ext) if dot and len(ext) <= 10 else name[:200]
        return name or _("file")

    @classmethod
    def free_name(cls, page, name: str) -> str:
        taken = set(cls.objects.filter(page=page).values_list("name", flat=True))
        if name not in taken:
            return name
        stem, dot, ext = name.rpartition(".")
        if not dot:
            stem, ext = name, ""
        n = 2
        while True:
            candidate = f"{stem} ({n}){dot}{ext}"
            if candidate not in taken:
                return candidate
            n += 1


class PageLink(models.Model):
    """
    Which boards (and nodes) a page cites with [[board:...]]. The board is kept by its public id, not as a
    foreign key: a link to a deleted board stays, shown as broken. Updated on every save of the page.
    """

    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="board_links")
    board_id = models.CharField(gettext_lazy("lavagna"), max_length=32, db_index=True)
    node_id = models.CharField(gettext_lazy("nodo"), max_length=64, blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["page", "board_id", "node_id"], name="unique_page_board_node")]
        verbose_name = gettext_lazy("collegamento a una lavagna")
        verbose_name_plural = gettext_lazy("collegamenti alle lavagne")

    def __str__(self):
        return f"{self.page} → {self.board_id}{'#' + self.node_id if self.node_id else ''}"

    @classmethod
    def sync(cls, page, refs):
        """`refs`: set of (board id, node id or '')."""
        wanted = set(refs)
        current = {(link.board_id, link.node_id): link.pk for link in cls.objects.filter(page=page)}
        stale = [pk for key, pk in current.items() if key not in wanted]
        if stale:
            cls.objects.filter(pk__in=stale).delete()
        cls.objects.bulk_create([cls(page=page, board_id=b, node_id=n) for b, n in wanted if (b, n) not in current])
