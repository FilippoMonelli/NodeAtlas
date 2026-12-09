"""
The boards app as it stands after 0010_scan_moved_to_inventory, in one step: what a new installation applies. An existing
database that already went through the steps it replaces counts it as applied (Django's squashed migrations).
"""

import boards.models
import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    replaces = [
        ("boards", "0001_initial"),
        ("boards", "0002_board_kind"),
        ("boards", "0003_boardversion"),
        ("boards", "0004_boardlink"),
        ("boards", "0005_userprofile"),
        ("boards", "0006_userprofile_theme_contacts_avatar"),
        ("boards", "0007_userprofile_board_list_view"),
        ("boards", "0008_ldapsettings"),
        ("boards", "0009_network_scan"),
        ("boards", "0010_scan_moved_to_inventory"),
    ]

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Board",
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
                    "public_id",
                    models.CharField(
                        default=boards.models.new_public_id,
                        editable=False,
                        max_length=32,
                        unique=True,
                        validators=[
                            django.core.validators.RegexValidator(
                                "^[a-z0-9][a-z0-9_-]{0,31}$"
                            )
                        ],
                        verbose_name="identificativo",
                    ),
                ),
                (
                    "name",
                    models.CharField(
                        default="Nuova lavagna", max_length=200, verbose_name="nome"
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("backup", "Schema dei backup"),
                            ("network", "Schema di rete"),
                        ],
                        default="backup",
                        max_length=10,
                        verbose_name="tipo",
                    ),
                ),
                (
                    "data",
                    models.JSONField(
                        blank=True, default=dict, verbose_name="contenuto"
                    ),
                ),
                (
                    "rev",
                    models.PositiveIntegerField(
                        default=0, editable=False, verbose_name="revisione"
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="creata il"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now,
                        editable=False,
                        verbose_name="modificata il",
                    ),
                ),
                (
                    "owner",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="owned_boards",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="proprietario",
                    ),
                ),
            ],
            options={
                "verbose_name": "lavagna",
                "verbose_name_plural": "lavagne",
                "ordering": ["-updated_at"],
            },
        ),
        migrations.CreateModel(
            name="BoardVersion",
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
                ("rev", models.PositiveIntegerField(verbose_name="revisione")),
                ("name", models.CharField(max_length=200, verbose_name="nome")),
                ("data", models.JSONField(default=dict, verbose_name="contenuto")),
                (
                    "label",
                    models.CharField(blank=True, max_length=100, verbose_name="nota"),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now, verbose_name="creata il"
                    ),
                ),
                (
                    "updated_at",
                    models.DateTimeField(
                        default=django.utils.timezone.now,
                        verbose_name="ultimo salvataggio",
                    ),
                ),
                (
                    "author",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="autore",
                    ),
                ),
                (
                    "board",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="versions",
                        to="boards.board",
                    ),
                ),
            ],
            options={
                "verbose_name": "versione",
                "verbose_name_plural": "versioni",
                "ordering": ["-id"],
            },
        ),
        migrations.CreateModel(
            name="LDAPSettings",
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
                    "enabled",
                    models.BooleanField(
                        default=True, verbose_name="accesso LDAP attivo"
                    ),
                ),
                (
                    "server_uri",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=300,
                        verbose_name="indirizzo del server",
                    ),
                ),
                (
                    "bind_dn",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=300,
                        verbose_name="account di servizio (DN)",
                    ),
                ),
                (
                    "bind_password_enc",
                    models.TextField(blank=True, default="", editable=False),
                ),
                (
                    "search_base",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=300,
                        verbose_name="base di ricerca",
                    ),
                ),
                (
                    "user_filter",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=500,
                        verbose_name="filtro utente",
                    ),
                ),
                (
                    "username_attr",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=60,
                        verbose_name="attributo del nome utente",
                    ),
                ),
                (
                    "start_tls",
                    models.BooleanField(default=False, verbose_name="StartTLS"),
                ),
                (
                    "verify_tls",
                    models.BooleanField(
                        default=True, verbose_name="verifica il certificato"
                    ),
                ),
                (
                    "ca_certs_file",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=300,
                        verbose_name="file dei certificati CA",
                    ),
                ),
                (
                    "require_group",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=300,
                        verbose_name="gruppo richiesto (DN)",
                    ),
                ),
                (
                    "group_filter",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=500,
                        verbose_name="filtro del gruppo",
                    ),
                ),
                (
                    "create_users",
                    models.BooleanField(
                        default=True, verbose_name="crea gli utenti al primo accesso"
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "updated_by",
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
                "verbose_name": "configurazione LDAP / Active Directory",
                "verbose_name_plural": "configurazione LDAP / Active Directory",
            },
        ),
        migrations.CreateModel(
            name="UserProfile",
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
                    "language",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("", "Automatica (lingua del browser)"),
                            ("it", "Italiano"),
                            ("en", "English"),
                        ],
                        default="",
                        max_length=5,
                        verbose_name="lingua",
                    ),
                ),
                (
                    "theme",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("", "Automatico (come il sistema)"),
                            ("light", "Chiaro"),
                            ("dark", "Scuro"),
                        ],
                        default="",
                        max_length=8,
                        verbose_name="tema",
                    ),
                ),
                (
                    "phone",
                    models.CharField(
                        blank=True, default="", max_length=40, verbose_name="telefono"
                    ),
                ),
                (
                    "job_title",
                    models.CharField(
                        blank=True,
                        default="",
                        max_length=120,
                        verbose_name="ruolo o mansione",
                    ),
                ),
                (
                    "avatar",
                    models.BinaryField(
                        blank=True, default=b"", verbose_name="immagine del profilo"
                    ),
                ),
                (
                    "avatar_type",
                    models.CharField(
                        blank=True, default="", editable=False, max_length=20
                    ),
                ),
                (
                    "avatar_updated",
                    models.DateTimeField(blank=True, editable=False, null=True),
                ),
                (
                    "board_view",
                    models.CharField(
                        choices=[("list", "Elenco"), ("grid", "Griglia")],
                        default="list",
                        max_length=4,
                        verbose_name="vista delle lavagne",
                    ),
                ),
                (
                    "show_backup",
                    models.BooleanField(
                        default=True, verbose_name="mostra gli schemi dei backup"
                    ),
                ),
                (
                    "show_network",
                    models.BooleanField(
                        default=True, verbose_name="mostra gli schemi di rete"
                    ),
                ),
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="profile",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "profilo",
                "verbose_name_plural": "profili",
            },
        ),
        migrations.CreateModel(
            name="BoardLink",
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
                ("node_id", models.CharField(max_length=64, verbose_name="nodo")),
                (
                    "child",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="parent_link",
                        to="boards.board",
                    ),
                ),
                (
                    "parent",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="child_links",
                        to="boards.board",
                    ),
                ),
            ],
            options={
                "verbose_name": "sotto-progetto",
                "verbose_name_plural": "sotto-progetti",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("parent", "node_id"), name="unique_subproject_node"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="BoardMember",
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
                    "role",
                    models.CharField(
                        choices=[("viewer", "Sola lettura"), ("editor", "Modifica")],
                        default="viewer",
                        max_length=10,
                        verbose_name="ruolo",
                    ),
                ),
                (
                    "board",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="members",
                        to="boards.board",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="board_memberships",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "condivisione",
                "verbose_name_plural": "condivisioni",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("board", "user"), name="unique_member_per_board"
                    )
                ],
            },
        ),
    ]
