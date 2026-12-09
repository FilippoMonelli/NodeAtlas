from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.db.models import Count
from django.conf import settings
from django.utils.html import format_html
from django.utils.text import format_lazy
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .ldap_admin import ldap_settings_view
from .models import Board, BoardLink, BoardMember, BoardVersion, LDAPSettings, UserProfile

admin.site.site_header = format_lazy(gettext_lazy("{name} · Amministrazione"), name=settings.APP_NAME)
admin.site.site_title = format_lazy(gettext_lazy("Amministrazione · {name}"), name=settings.APP_NAME)
admin.site.index_title = gettext_lazy("Utenti, lavagne e accesso")


class BoardMemberInline(admin.TabularInline):
    model = BoardMember
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Board)
class BoardAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "owner", "public_id", "rev", "updated_at")
    list_filter = ("kind", "owner")
    search_fields = ("name", "public_id", "owner__username")
    readonly_fields = ("public_id", "rev", "created_at", "updated_at")
    autocomplete_fields = ["owner"]
    inlines = [BoardMemberInline]
    # Content is edited in the editor: the panel does not need it, and the JSON is large.
    exclude = ("data",)


@admin.register(BoardVersion)
class BoardVersionAdmin(admin.ModelAdmin):
    """Browsing only: restoring is done from the editor (File → Version history)."""

    list_display = ("board", "rev", "name", "author", "label", "updated_at")
    list_filter = ("board",)
    readonly_fields = ("board", "rev", "name", "author", "label", "created_at", "updated_at")
    exclude = ("data",)

    def has_add_permission(self, request):
        return False


@admin.register(BoardLink)
class BoardLinkAdmin(admin.ModelAdmin):
    """Browsing only: sub-projects are managed from the editor ("Sub-project" node)."""

    list_display = ("parent", "child", "node_id")
    readonly_fields = ("parent", "child", "node_id")

    def has_add_permission(self, request):
        return False


class UserProfileInline(admin.StackedInline):
    """Each user's profile (contact details, language, theme): the same fields users change in their own profile page."""

    model = UserProfile
    can_delete = False
    extra = 1  # with max_num=1: a single form, ready even for users who have no profile yet
    max_num = 1
    exclude = ("board_view", "show_backup", "show_network")  # changed from the board list


@admin.register(LDAPSettings)
class LDAPSettingsAdmin(admin.ModelAdmin):
    """A single page (not a list): Active Directory configuration with a connection test. Superusers only."""

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    has_view_permission = has_change_permission = lambda self, request, obj=None: self.has_module_permission(request)  # noqa: E731

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        return ldap_settings_view(request, self.admin_site, self)


User = get_user_model()
admin.site.unregister(User)


class OriginFilter(admin.SimpleListFilter):
    title = gettext_lazy("origine")
    parameter_name = "origin"

    def lookups(self, request, model_admin):
        return [("local", _("Locale (con password)")), ("directory", _("Active Directory"))]

    def queryset(self, request, queryset):
        # Users who sign in through the directory have no password usable in the app (it starts with "!").
        if self.value() == "directory":
            return queryset.filter(password__startswith="!")
        if self.value() == "local":
            return queryset.exclude(password__startswith="!")
        return queryset


@admin.register(User)
class NodeAtlasUserAdmin(UserAdmin):
    """Users: where they come from (local or directory), whether they are blocked, how many boards they have; bulk block and unblock."""

    inlines = [UserProfileInline]
    list_display = ("username", "full_name", "origin", "state", "role", "boards", "last_login")
    list_filter = ("is_active", OriginFilter, "is_staff", "is_superuser")
    search_fields = ("username", "first_name", "last_name", "email")
    actions = ["block_users", "unblock_users"]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_boards=Count("owned_boards", distinct=True))

    @admin.display(description=gettext_lazy("nome"), ordering="last_name")
    def full_name(self, user):
        return format_html('<span class="user-name">{}<small>{}</small></span>', user.get_full_name() or "—", user.email)

    @admin.display(description=gettext_lazy("origine"))
    def origin(self, user):
        if user.has_usable_password():
            return format_html('<span class="pill">{}</span>', _("Locale"))
        return format_html('<span class="pill dir">{}</span>', _("Active Directory"))

    @admin.display(description=gettext_lazy("stato"), ordering="is_active")
    def state(self, user):
        if user.is_active:
            return format_html('<span class="pill ok">{}</span>', _("Attivo"))
        return format_html('<span class="pill bad">{}</span>', _("Bloccato"))

    @admin.display(description=gettext_lazy("ruolo"))
    def role(self, user):
        if user.is_superuser:
            return _("Amministratore")
        return _("Staff") if user.is_staff else _("Utente")

    @admin.display(description=gettext_lazy("lavagne"), ordering="_boards")
    def boards(self, user):
        return user._boards

    @admin.action(description=gettext_lazy("Blocca gli utenti selezionati (non potranno più entrare)"))
    def block_users(self, request, queryset):
        users = queryset.exclude(pk=request.user.pk)
        if queryset.filter(pk=request.user.pk).exists():
            self.message_user(request, _("Il tuo utente non si può bloccare da qui."), messages.WARNING)
        remaining = User.objects.filter(is_active=True, is_superuser=True).exclude(pk__in=users.values("pk"))
        if not remaining.exists():
            self.message_user(request, _("Non si può bloccare l'ultimo amministratore attivo."), messages.ERROR)
            return
        count = users.filter(is_active=True).update(is_active=False)
        self.message_user(request, _("Utenti bloccati: {n}.").format(n=count), messages.SUCCESS)

    @admin.action(description=gettext_lazy("Sblocca gli utenti selezionati"))
    def unblock_users(self, request, queryset):
        count = queryset.filter(is_active=False).update(is_active=True)
        self.message_user(request, _("Utenti sbloccati: {n}.").format(n=count), messages.SUCCESS)

    def save_model(self, request, obj, form, change):
        # You cannot remove your own access, nor be left without active administrators.
        if change and not obj.is_active:
            others = User.objects.filter(is_active=True, is_superuser=True).exclude(pk=obj.pk)
            if obj.pk == request.user.pk or (obj.is_superuser and not others.exists()):
                obj.is_active = True
                self.message_user(request, _("Questo utente non si può bloccare: è l'amministratore in uso o l'ultimo attivo."), messages.ERROR)
        super().save_model(request, obj, form, change)
