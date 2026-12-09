"""Inventory in the admin panel: mostly for looking things up; the boards and the dashboard are where they change."""

from django.contrib import admin

from .models import Asset, AssetStatus, DiscoveredItem, HostAgent, InventoryEvent, Relation


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "board", "site", "state", "origin", "show_on_screen", "removed_at")
    list_filter = ("kind", "state", "origin", "show_on_screen", "board")
    search_fields = ("name", "hostname", "mac", "site", "responsible", "node_id")
    readonly_fields = ("board", "node_id", "node_type", "state", "latency_ms", "detail", "checked_at", "changed_at",
                       "metrics", "created_at", "updated_at", "removed_at")
    raw_id_fields = ("parent",)


@admin.register(Relation)
class RelationAdmin(admin.ModelAdmin):
    list_display = ("source", "kind", "target", "board", "edge_id")
    list_filter = ("kind", "board")
    raw_id_fields = ("source", "target")


@admin.register(DiscoveredItem)
class DiscoveredItemAdmin(admin.ModelAdmin):
    list_display = ("ip", "mac", "hostname", "vendor", "state", "board", "first_seen", "last_seen")
    list_filter = ("state", "board")
    search_fields = ("ip", "mac", "hostname", "vendor")
    readonly_fields = ("last_job_id", "asset", "first_seen", "last_seen", "deep_scanned_at")


@admin.register(AssetStatus)
class AssetStatusAdmin(admin.ModelAdmin):
    list_display = ("asset", "checked_at", "result", "latency_ms", "port", "protocol")
    list_filter = ("result",)
    raw_id_fields = ("asset",)
    date_hierarchy = "checked_at"


@admin.register(InventoryEvent)
class InventoryEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "board", "message", "user")
    list_filter = ("kind", "board")
    search_fields = ("message",)
    raw_id_fields = ("asset", "item")
    date_hierarchy = "created_at"


@admin.register(HostAgent)
class HostAgentAdmin(admin.ModelAdmin):
    """Tokens are created from the editor (scan panel), where the plain token is shown once."""

    list_display = ("name", "board", "asset", "last_seen", "version", "revoked_at")
    list_filter = ("board",)
    search_fields = ("name",)
    readonly_fields = ("board", "asset", "token_hint", "created_by", "created_at", "last_seen", "last_ip", "version", "revoked_at")
    exclude = ("token_hash",)

    def has_add_permission(self, request):
        return False
