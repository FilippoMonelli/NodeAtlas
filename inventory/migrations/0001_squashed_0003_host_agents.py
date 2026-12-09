"""
The inventory app as it stands after 0003_host_agents, in one step: what a new installation applies. An existing
database that already went through the steps it replaces counts it as applied (Django's squashed migrations).

DiscoveredItem.last_job_id is already the plain id of 0004 here: a new installation never depends on the scan app.
"""

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    replaces = [
        ("inventory", "0001_initial"),
        ("inventory", "0002_from_boards"),
        ("inventory", "0003_host_agents"),
    ]

    dependencies = [
        ("boards", "0001_squashed_0010_scan_moved_to_inventory"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Asset",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "node_id",
                    models.CharField(
                        blank=True, default="", max_length=64, verbose_name="nodo"
                    ),
                ),
                (
                    "node_type",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=20,
                        verbose_name="tipo di nodo",
                    ),
                ),
                (
                    "name",
                    models.CharField(
                        blank=True, default="", max_length=200, verbose_name="nome"
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("physical_server", "Server fisico"),
                            ("vm", "Macchina virtuale"),
                            ("container", "Container"),
                            ("service", "Servizio"),
                            ("switch", "Switch"),
                            ("router", "Router"),
                            ("firewall", "Firewall"),
                            ("access_point", "Access point / ponte radio"),
                            ("client", "Client"),
                            ("other", "Altro"),
                        ],
                        default="other",
                        max_length=20,
                        verbose_name="tipo",
                    ),
                ),
                (
                    "ip_addresses",
                    models.JSONField(
                        blank=True, default=list, verbose_name="indirizzi IP"
                    ),
                ),
                (
                    "mac",
                    models.CharField(
                        blank=True, default="", max_length=17, verbose_name="MAC"
                    ),
                ),
                (
                    "hostname",
                    models.CharField(
                        blank=True, default="", max_length=255, verbose_name="nome host"
                    ),
                ),
                (
                    "site",
                    models.CharField(
                        blank=True, default="", max_length=200, verbose_name="sede"
                    ),
                ),
                (
                    "responsible",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=200,
                        verbose_name="responsabile",
                    ),
                ),
                (
                    "notes",
                    models.TextField(blank=True, default="", verbose_name="note"),
                ),
                (
                    "tags",
                    models.JSONField(blank=True, default=list, verbose_name="tag"),
                ),
                (
                    "origin",
                    models.CharField(
                        choices=[
                            ("drawn", "Disegnato"),
                            ("discovered", "Scoperto"),
                            ("imported", "Importato"),
                            ("agent", "Agente"),
                            ("manual", "Inserito a mano"),
                        ],
                        default="drawn",
                        max_length=12,
                        verbose_name="origine",
                    ),
                ),
                ("pos_x", models.FloatField(blank=True, null=True)),
                ("pos_y", models.FloatField(blank=True, null=True)),
                (
                    "show_on_screen",
                    models.BooleanField(
                        default=False, verbose_name="visibile sullo schermo"
                    ),
                ),
                (
                    "monitor",
                    models.JSONField(
                        blank=True, default=dict, verbose_name="controllo"
                    ),
                ),
                (
                    "port",
                    models.PositiveIntegerField(
                        blank=True, null=True, verbose_name="porta"
                    ),
                ),
                (
                    "protocol",
                    models.CharField(
                        blank=True,
                        choices=[("tcp", "TCP"), ("udp", "UDP")],
                        default="",
                        max_length=3,
                        verbose_name="protocollo",
                    ),
                ),
                (
                    "services",
                    models.JSONField(
                        blank=True, default=list, verbose_name="porte aperte"
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("up", "Attivo"),
                            ("degraded", "Degradato"),
                            ("down", "Non raggiungibile"),
                            ("unknown", "Sconosciuto"),
                            ("unmonitored", "Non monitorato"),
                        ],
                        default="unmonitored",
                        max_length=12,
                        verbose_name="stato",
                    ),
                ),
                ("latency_ms", models.FloatField(blank=True, null=True)),
                ("detail", models.CharField(blank=True, default="", max_length=200)),
                ("checked_at", models.DateTimeField(blank=True, null=True)),
                ("changed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "last_sampled_at",
                    models.DateTimeField(blank=True, editable=False, null=True),
                ),
                ("metrics", models.JSONField(blank=True, default=dict, editable=False)),
                (
                    "created_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now, editable=False
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "removed_at",
                    models.DateTimeField(blank=True, editable=False, null=True),
                ),
                (
                    "board",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="assets",
                        to="boards.board",
                    ),
                ),
                (
                    "parent",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="children",
                        to="inventory.asset",
                        verbose_name="ospitato da",
                    ),
                ),
            ],
            options={
                "verbose_name": "asset",
                "verbose_name_plural": "asset",
                "ordering": ["board_id", "name", "id"],
            },
        ),
        migrations.CreateModel(
            name="AssetStatus",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "checked_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now, verbose_name="data e ora"
                    ),
                ),
                (
                    "result",
                    models.CharField(
                        choices=[
                            ("up", "Attivo"),
                            ("degraded", "Degradato"),
                            ("down", "Non raggiungibile"),
                            ("unknown", "Sconosciuto"),
                        ],
                        max_length=10,
                        verbose_name="esito",
                    ),
                ),
                (
                    "latency_ms",
                    models.FloatField(
                        blank=True, null=True, verbose_name="latenza (ms)"
                    ),
                ),
                (
                    "port",
                    models.PositiveIntegerField(
                        blank=True, null=True, verbose_name="porta"
                    ),
                ),
                (
                    "protocol",
                    models.CharField(
                        blank=True, default="", max_length=5, verbose_name="protocollo"
                    ),
                ),
                ("detail", models.CharField(blank=True, default="", max_length=200)),
                (
                    "asset",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="statuses",
                        to="inventory.asset",
                    ),
                ),
            ],
            options={
                "verbose_name": "stato rilevato",
                "verbose_name_plural": "stati rilevati",
                "ordering": ["-checked_at", "-id"],
            },
        ),
        migrations.CreateModel(
            name="DiscoveredItem",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("ip", models.GenericIPAddressField(protocol="IPv4")),
                ("mac", models.CharField(blank=True, default="", max_length=17)),
                ("vendor", models.CharField(blank=True, default="", max_length=120)),
                ("hostname", models.CharField(blank=True, default="", max_length=255)),
                ("os_guess", models.CharField(blank=True, default="", max_length=160)),
                ("services", models.JSONField(blank=True, default=list)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("pending", "Da esaminare"),
                            ("approved", "Nell'inventario"),
                            ("hidden", "Nascosto"),
                            ("ignored", "Ignorato"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=10,
                    ),
                ),
                ("node_id", models.CharField(blank=True, default="", max_length=64)),
                ("first_seen", models.DateTimeField(default=django.utils.timezone.now)),
                ("last_seen", models.DateTimeField(default=django.utils.timezone.now)),
                ("deep_scanned_at", models.DateTimeField(blank=True, null=True)),
                ("last_job_id", models.BigIntegerField(blank=True, null=True)),
                (
                    "asset",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="discoveries",
                        to="inventory.asset",
                    ),
                ),
                (
                    "board",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="discovered",
                        to="boards.board",
                    ),
                ),
            ],
            options={
                "verbose_name": "elemento scoperto",
                "verbose_name_plural": "elementi scoperti",
                "ordering": ["ip"],
            },
        ),
        migrations.CreateModel(
            name="HostAgent",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=80, verbose_name="nome")),
                (
                    "token_hash",
                    models.CharField(editable=False, max_length=64, unique=True),
                ),
                (
                    "token_hint",
                    models.CharField(default="", editable=False, max_length=16),
                ),
                (
                    "interval",
                    models.PositiveIntegerField(
                        default=60, verbose_name="intervallo (secondi)"
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now, editable=False
                    ),
                ),
                (
                    "last_seen",
                    models.DateTimeField(blank=True, editable=False, null=True),
                ),
                (
                    "last_ip",
                    models.GenericIPAddressField(blank=True, editable=False, null=True),
                ),
                (
                    "version",
                    models.CharField(
                        blank=True, default="", editable=False, max_length=40
                    ),
                ),
                (
                    "revoked_at",
                    models.DateTimeField(blank=True, editable=False, null=True),
                ),
                (
                    "asset",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="host_agents",
                        to="inventory.asset",
                    ),
                ),
                (
                    "board",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="host_agents",
                        to="boards.board",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "agente sulla macchina",
                "verbose_name_plural": "agenti sulle macchine",
                "ordering": ["name", "id"],
            },
        ),
        migrations.CreateModel(
            name="InventoryEvent",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("state", "Cambio di stato"),
                            ("discovered", "Dispositivo sconosciuto"),
                            ("added", "Aggiunto"),
                            ("removed", "Rimosso"),
                            ("changed", "Modificato"),
                        ],
                        max_length=12,
                    ),
                ),
                ("old_state", models.CharField(blank=True, default="", max_length=12)),
                ("new_state", models.CharField(blank=True, default="", max_length=12)),
                ("message", models.CharField(blank=True, default="", max_length=300)),
                (
                    "created_at",
                    models.DateTimeField(
                        db_index=True, default=django.utils.timezone.now
                    ),
                ),
                (
                    "asset",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="events",
                        to="inventory.asset",
                    ),
                ),
                (
                    "board",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="inventory_events",
                        to="boards.board",
                    ),
                ),
                (
                    "item",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="events",
                        to="inventory.discovereditem",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "evento",
                "verbose_name_plural": "eventi",
                "ordering": ["-id"],
            },
        ),
        migrations.CreateModel(
            name="Relation",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("depends_on", "Dipende da"),
                            ("connected_to", "Collegato a"),
                        ],
                        default="connected_to",
                        max_length=14,
                        verbose_name="tipo",
                    ),
                ),
                ("edge_id", models.CharField(blank=True, default="", max_length=64)),
                (
                    "label",
                    models.CharField(
                        blank=True, default="", max_length=200, verbose_name="etichetta"
                    ),
                ),
                (
                    "board",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="relations",
                        to="boards.board",
                    ),
                ),
                (
                    "source",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="relations_out",
                        to="inventory.asset",
                        verbose_name="origine",
                    ),
                ),
                (
                    "target",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="relations_in",
                        to="inventory.asset",
                        verbose_name="destinazione",
                    ),
                ),
            ],
            options={
                "verbose_name": "relazione",
                "verbose_name_plural": "relazioni",
            },
        ),
        migrations.AddIndex(
            model_name="asset",
            index=models.Index(
                fields=["board", "mac"], name="inventory_a_board_i_0d607e_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="asset",
            index=models.Index(fields=["state"], name="inventory_a_state_5f2908_idx"),
        ),
        migrations.AddConstraint(
            model_name="asset",
            constraint=models.UniqueConstraint(
                condition=models.Q(("node_id", ""), _negated=True),
                fields=("board", "node_id"),
                name="unique_asset_per_node",
            ),
        ),
        migrations.AddIndex(
            model_name="assetstatus",
            index=models.Index(
                fields=["asset", "checked_at"], name="inventory_a_asset_i_9f501f_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="assetstatus",
            index=models.Index(
                fields=["checked_at"], name="inventory_a_checked_180220_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="discovereditem",
            index=models.Index(
                fields=["board", "ip"], name="inventory_d_board_i_384ccf_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="discovereditem",
            index=models.Index(
                fields=["board", "mac"], name="inventory_d_board_i_8c4ae1_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="inventoryevent",
            index=models.Index(
                fields=["board", "id"], name="inventory_i_board_i_89559e_idx"
            ),
        ),
        migrations.AddConstraint(
            model_name="relation",
            constraint=models.UniqueConstraint(
                condition=models.Q(("edge_id", ""), _negated=True),
                fields=("board", "edge_id"),
                name="unique_relation_per_edge",
            ),
        ),
    ]
