from django.contrib import admin

from .models import Attachment, Page, PageVersion, Space, SpaceMember


class SpaceMemberInline(admin.TabularInline):
    model = SpaceMember
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Space)
class SpaceAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "public_id", "updated_at")
    search_fields = ("name", "public_id", "owner__username")
    readonly_fields = ("public_id", "created_at", "updated_at")
    autocomplete_fields = ["owner"]
    inlines = [SpaceMemberInline]


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    """Browsing only: pages are written from the documentation section."""

    list_display = ("title", "space", "slug", "rev", "updated_by", "updated_at")
    list_filter = ("space",)
    search_fields = ("title", "slug", "space__name")
    readonly_fields = ("space", "parent", "title", "slug", "body", "rev", "created_at", "updated_at", "updated_by")


@admin.register(PageVersion)
class PageVersionAdmin(admin.ModelAdmin):
    list_display = ("page", "rev", "title", "author", "label", "updated_at")
    readonly_fields = ("page", "rev", "title", "body", "author", "label", "created_at", "updated_at")


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ("name", "page", "content_type", "size", "uploaded_by", "created_at")
    search_fields = ("name", "page__title")
    exclude = ("data",)
    readonly_fields = ("page", "name", "content_type", "size", "uploaded_by", "created_at")
