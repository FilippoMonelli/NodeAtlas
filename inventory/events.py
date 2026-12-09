"""Inventory events: the dashboard timeline and what the WebSocket pushes to the open pages."""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone


def record_event(board, *, kind, asset=None, item=None, old_state="", new_state="", message="", user=None):
    from .models import InventoryEvent

    return InventoryEvent.objects.create(
        board=board, asset=asset, item=item, kind=kind, old_state=old_state, new_state=new_state,
        message=str(message)[:300], user=user if getattr(user, "is_authenticated", False) else None,
    )


def prune(now=None) -> dict:
    """Deletes events and check results older than the configured retention. Returns the counts."""
    from .models import AssetStatus, InventoryEvent

    now = now or timezone.now()
    statuses, _ = AssetStatus.objects.filter(checked_at__lt=now - timedelta(days=settings.INVENTORY_HISTORY_DAYS)).delete()
    events, _ = InventoryEvent.objects.filter(created_at__lt=now - timedelta(days=settings.INVENTORY_EVENT_DAYS)).delete()
    return {"statuses": statuses, "events": events}
