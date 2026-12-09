"""
Inventory shared by the boards, the network scan and the dashboard.

A board (network diagram) stays the *drawing*: its JSON says where things are and how they look. Every real
device drawn on it is also an **Asset** here, kept in step on every save (see inventory/sync.py), together with
what the drawing does not hold: the parent (a VM on its physical server), the person in charge, tags, the
"show on the office screen" flag, the latest status. Assets that are not drawn (VMs, containers, services hosted
by a server) live only here and are shown by expanding their parent.

    Asset            a thing in the inventory (drawn, discovered by a scan, imported, reported by an agent)
    AssetStatus      one check result (state, latency, port and protocol for services): the history
    Relation         "depends on" / "connected to" between two assets (board links become "connected to")
    DiscoveredItem   what a scan found that matches no asset yet: waiting for someone to approve it
    InventoryEvent   what changed and when: the timeline of the dashboard and what the WebSocket pushes
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy

from boards.models import Board


class State(models.TextChoices):
    """Status of an asset. `unknown` = monitored but no answer yet; `unmonitored` = nobody checks it (grey)."""

    UP = "up", gettext_lazy("Attivo")
    DEGRADED = "degraded", gettext_lazy("Degradato")
    DOWN = "down", gettext_lazy("Non raggiungibile")
    UNKNOWN = "unknown", gettext_lazy("Sconosciuto")
    UNMONITORED = "unmonitored", gettext_lazy("Non monitorato")


class AssetQuerySet(models.QuerySet):
    def alive(self):
        """Assets that exist now (not removed from their board)."""
        return self.filter(removed_at__isnull=True)

    def visible_to(self, user):
        """Assets of the boards the user can open."""
        return self.filter(board__in=Board.objects.visible_to(user))


class Asset(models.Model):
    class Kind(models.TextChoices):
        PHYSICAL_SERVER = "physical_server", gettext_lazy("Server fisico")
        VM = "vm", gettext_lazy("Macchina virtuale")
        CONTAINER = "container", gettext_lazy("Container")
        SERVICE = "service", gettext_lazy("Servizio")
        SWITCH = "switch", gettext_lazy("Switch")
        ROUTER = "router", gettext_lazy("Router")
        FIREWALL = "firewall", gettext_lazy("Firewall")
        ACCESS_POINT = "access_point", gettext_lazy("Access point / ponte radio")
        CLIENT = "client", gettext_lazy("Client")
        OTHER = "other", gettext_lazy("Altro")

    # Kinds that can host others (the map expands them) and kinds that only exist inside a host.
    HOSTS = (Kind.PHYSICAL_SERVER, Kind.VM, Kind.CONTAINER)
    HOSTED = (Kind.VM, Kind.CONTAINER, Kind.SERVICE)

    class Origin(models.TextChoices):
        DRAWN = "drawn", gettext_lazy("Disegnato")
        DISCOVERED = "discovered", gettext_lazy("Scoperto")
        IMPORTED = "imported", gettext_lazy("Importato")
        AGENT = "agent", gettext_lazy("Agente")
        MANUAL = "manual", gettext_lazy("Inserito a mano")

    class Protocol(models.TextChoices):
        TCP = "tcp", "TCP"
        UDP = "udp", "UDP"

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="assets")
    # The node of the drawing ("" for assets that are not drawn: VMs, containers, services of a host).
    node_id = models.CharField(gettext_lazy("nodo"), max_length=64, blank=True, default="")
    node_type = models.CharField(gettext_lazy("tipo di nodo"), max_length=20, blank=True, default="")
    name = models.CharField(gettext_lazy("nome"), max_length=200, blank=True, default="")
    kind = models.CharField(gettext_lazy("tipo"), max_length=20, choices=Kind.choices, default=Kind.OTHER)
    parent = models.ForeignKey(
        "self", verbose_name=gettext_lazy("ospitato da"), null=True, blank=True, on_delete=models.SET_NULL,
        related_name="children",
    )
    ip_addresses = models.JSONField(gettext_lazy("indirizzi IP"), default=list, blank=True)
    mac = models.CharField(gettext_lazy("MAC"), max_length=17, blank=True, default="")
    hostname = models.CharField(gettext_lazy("nome host"), max_length=255, blank=True, default="")
    site = models.CharField(gettext_lazy("sede"), max_length=200, blank=True, default="")
    responsible = models.CharField(gettext_lazy("responsabile"), max_length=200, blank=True, default="")
    notes = models.TextField(gettext_lazy("note"), blank=True, default="")
    tags = models.JSONField(gettext_lazy("tag"), default=list, blank=True)
    origin = models.CharField(gettext_lazy("origine"), max_length=12, choices=Origin.choices, default=Origin.DRAWN)
    # Position on the board (a copy of the drawing's x, y; null for assets that are not drawn)
    pos_x = models.FloatField(null=True, blank=True)
    pos_y = models.FloatField(null=True, blank=True)
    show_on_screen = models.BooleanField(gettext_lazy("visibile sullo schermo"), default=False)
    # Live check: {method: ping|tcp|http|https, port, path}; {} = not monitored. For drawn nodes it is the
    # drawing's `monitor`; services default to a TCP check of their port on the host's address.
    monitor = models.JSONField(gettext_lazy("controllo"), default=dict, blank=True)
    port = models.PositiveIntegerField(gettext_lazy("porta"), null=True, blank=True)  # services
    protocol = models.CharField(gettext_lazy("protocollo"), max_length=3, choices=Protocol.choices, blank=True, default="")
    # Open ports seen by the last deep scan: [{port, proto, name, product, version}]
    services = models.JSONField(gettext_lazy("porte aperte"), default=list, blank=True)
    # Latest check, copied here so lists and the map need no query on the history
    state = models.CharField(gettext_lazy("stato"), max_length=12, choices=State.choices, default=State.UNMONITORED)
    latency_ms = models.FloatField(null=True, blank=True)
    detail = models.CharField(max_length=200, blank=True, default="")
    checked_at = models.DateTimeField(null=True, blank=True)
    changed_at = models.DateTimeField(null=True, blank=True)
    last_sampled_at = models.DateTimeField(null=True, blank=True, editable=False)
    # Metrics reported by a host agent (phase 3): {cpu, memory, disk, uptime, os, ...}
    metrics = models.JSONField(default=dict, blank=True, editable=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    # Removed from the drawing: kept (with its children and history) so an undo brings it back as it was
    removed_at = models.DateTimeField(null=True, blank=True, editable=False)

    objects = AssetQuerySet.as_manager()

    class Meta:
        ordering = ["board_id", "name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["board", "node_id"], condition=~Q(node_id=""), name="unique_asset_per_node"),
        ]
        indexes = [models.Index(fields=["board", "mac"]), models.Index(fields=["state"])]
        verbose_name = gettext_lazy("asset")
        verbose_name_plural = gettext_lazy("asset")

    def __str__(self):
        return self.name or self.hostname or (self.ip_addresses[0] if self.ip_addresses else f"#{self.pk}")

    @property
    def ip(self) -> str:
        """The main address (the first one)."""
        return self.ip_addresses[0] if self.ip_addresses else ""

    @property
    def monitored(self) -> bool:
        return bool(self.monitor and self.monitor.get("method"))

    @property
    def drawn(self) -> bool:
        return bool(self.node_id)


class AssetStatus(models.Model):
    """
    A check result. The agents check every ~30 s: a row is kept when the state changes and otherwise once every
    INVENTORY_SAMPLE_SECONDS (enough for the latency chart); rows older than INVENTORY_HISTORY_DAYS are deleted.
    """

    class Result(models.TextChoices):
        UP = "up", gettext_lazy("Attivo")
        DEGRADED = "degraded", gettext_lazy("Degradato")
        DOWN = "down", gettext_lazy("Non raggiungibile")
        UNKNOWN = "unknown", gettext_lazy("Sconosciuto")

    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="statuses")
    checked_at = models.DateTimeField(gettext_lazy("data e ora"), default=timezone.now)
    result = models.CharField(gettext_lazy("esito"), max_length=10, choices=Result.choices)
    latency_ms = models.FloatField(gettext_lazy("latenza (ms)"), null=True, blank=True)
    port = models.PositiveIntegerField(gettext_lazy("porta"), null=True, blank=True)
    protocol = models.CharField(gettext_lazy("protocollo"), max_length=5, blank=True, default="")
    detail = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        ordering = ["-checked_at", "-id"]
        indexes = [models.Index(fields=["asset", "checked_at"]), models.Index(fields=["checked_at"])]
        verbose_name = gettext_lazy("stato rilevato")
        verbose_name_plural = gettext_lazy("stati rilevati")

    def __str__(self):
        return f"{self.asset} {self.result} @ {self.checked_at:%Y-%m-%d %H:%M:%S}"


class Relation(models.Model):
    class Kind(models.TextChoices):
        DEPENDS_ON = "depends_on", gettext_lazy("Dipende da")
        CONNECTED_TO = "connected_to", gettext_lazy("Collegato a")

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="relations")
    source = models.ForeignKey(Asset, verbose_name=gettext_lazy("origine"), on_delete=models.CASCADE, related_name="relations_out")
    target = models.ForeignKey(Asset, verbose_name=gettext_lazy("destinazione"), on_delete=models.CASCADE, related_name="relations_in")
    kind = models.CharField(gettext_lazy("tipo"), max_length=14, choices=Kind.choices, default=Kind.CONNECTED_TO)
    # The board link it comes from ("" for relations added in the inventory, which board saves leave alone)
    edge_id = models.CharField(max_length=64, blank=True, default="")
    label = models.CharField(gettext_lazy("etichetta"), max_length=200, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["board", "edge_id"], condition=~Q(edge_id=""), name="unique_relation_per_edge"),
        ]
        verbose_name = gettext_lazy("relazione")
        verbose_name_plural = gettext_lazy("relazioni")

    def __str__(self):
        return f"{self.source} → {self.target} ({self.kind})"


class DiscoveredItem(models.Model):
    """What a scan found that matches no asset: waiting for someone to add it, hide it or ignore it."""

    class State(models.TextChoices):
        PENDING = "pending", gettext_lazy("Da esaminare")
        APPROVED = "approved", gettext_lazy("Nell'inventario")
        HIDDEN = "hidden", gettext_lazy("Nascosto")
        IGNORED = "ignored", gettext_lazy("Ignorato")

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="discovered")
    ip = models.GenericIPAddressField(protocol="IPv4")
    mac = models.CharField(max_length=17, blank=True, default="")
    vendor = models.CharField(max_length=120, blank=True, default="")
    hostname = models.CharField(max_length=255, blank=True, default="")
    os_guess = models.CharField(max_length=160, blank=True, default="")
    services = models.JSONField(default=list, blank=True)  # [{port, proto, name, product, version}]
    state = models.CharField(max_length=10, choices=State.choices, default=State.PENDING, db_index=True)
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.SET_NULL, related_name="discoveries")
    node_id = models.CharField(max_length=64, blank=True, default="")  # the node created on the board, if any
    first_seen = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)
    deep_scanned_at = models.DateTimeField(null=True, blank=True)
    # The scan that saw it last (scanning.ScanJob). A plain id, not a foreign key: the inventory does not depend on
    # the scan feature (config/features.py), whose tables may not exist.
    last_job_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["ip"]
        indexes = [models.Index(fields=["board", "ip"]), models.Index(fields=["board", "mac"])]
        verbose_name = gettext_lazy("elemento scoperto")
        verbose_name_plural = gettext_lazy("elementi scoperti")

    def __str__(self):
        return f"{self.ip} ({self.state})"


class InventoryEvent(models.Model):
    """Something that happened in the inventory: the dashboard timeline and the real-time updates."""

    class Kind(models.TextChoices):
        STATE = "state", gettext_lazy("Cambio di stato")
        DISCOVERED = "discovered", gettext_lazy("Dispositivo sconosciuto")
        ADDED = "added", gettext_lazy("Aggiunto")
        REMOVED = "removed", gettext_lazy("Rimosso")
        CHANGED = "changed", gettext_lazy("Modificato")

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="inventory_events")
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.CASCADE, related_name="events")
    item = models.ForeignKey(DiscoveredItem, null=True, blank=True, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    old_state = models.CharField(max_length=12, blank=True, default="")
    new_state = models.CharField(max_length=12, blank=True, default="")
    message = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["board", "id"])]
        verbose_name = gettext_lazy("evento")
        verbose_name_plural = gettext_lazy("eventi")

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.kind} {self.message}"


class HostAgent(models.Model):
    """
    A small program on one machine (the `hostagent/` folder) that sends its inventory and metrics to the server
    every minute or so (push: it works across VLANs and firewalls that block the scans). One token per agent,
    revoked one at a time. The agent's reports keep its asset "up"; a silent agent makes it "down".
    """

    TOKEN_PREFIX = "lvh_"

    board = models.ForeignKey(Board, on_delete=models.CASCADE, related_name="host_agents")
    asset = models.ForeignKey(Asset, null=True, blank=True, on_delete=models.SET_NULL, related_name="host_agents")
    name = models.CharField(gettext_lazy("nome"), max_length=80)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    token_hint = models.CharField(max_length=16, editable=False, default="")
    interval = models.PositiveIntegerField(gettext_lazy("intervallo (secondi)"), default=60)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    last_seen = models.DateTimeField(null=True, blank=True, editable=False)
    last_ip = models.GenericIPAddressField(null=True, blank=True, editable=False)
    version = models.CharField(max_length=40, blank=True, default="", editable=False)
    revoked_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["name", "id"]
        verbose_name = gettext_lazy("agente sulla macchina")
        verbose_name_plural = gettext_lazy("agenti sulle macchine")

    def __str__(self):
        return f"{self.name} ({self.board})"

    @staticmethod
    def hash_token(token: str) -> str:
        import hashlib

        return hashlib.sha256(token.encode()).hexdigest()

    @classmethod
    def issue(cls, board, name, user, interval=60):
        """Creates the agent. Returns (agent, plain-text token): the token cannot be recovered afterwards."""
        import secrets

        token = cls.TOKEN_PREFIX + secrets.token_urlsafe(32)
        agent = cls.objects.create(board=board, name=name, created_by=user, interval=interval,
                                   token_hash=cls.hash_token(token), token_hint=token[: len(cls.TOKEN_PREFIX) + 4])
        return agent, token

    @classmethod
    def authenticate(cls, token: str):
        if not token.startswith(cls.TOKEN_PREFIX):
            return None
        return cls.objects.select_related("board", "asset").filter(token_hash=cls.hash_token(token), revoked_at__isnull=True).first()

    @property
    def silent_after(self) -> int:
        """Seconds without a report after which the machine counts as down (three missed reports)."""
        return max(90, self.interval * 3)
