"""
Sign-in with Active Directory / LDAP credentials.

It is configured from the admin panel or, without a saved configuration, with LDAP_SERVER_URI and the other
.env variables (see ldap_config and README). Local users keep working: ModelBackend is always tried first.

Flow: look up the user with the service account (or anonymously), then bind with the
DN found and the password typed. The password is never stored: the Django user
created has an unusable password.
"""

import logging
import ssl

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import BaseBackend
from django.utils.translation import gettext as _
from ldap3 import BASE, NONE, SUBTREE, Connection, Server, Tls
from ldap3.core.exceptions import (
    LDAPBindError,
    LDAPException,
    LDAPInvalidCredentialsResult,
    LDAPSocketOpenError,
    LDAPSocketReceiveError,
)
from ldap3.utils.conv import escape_filter_chars

from . import ldap_config

log = logging.getLogger(__name__)

# Group membership, also through nested groups (Active Directory specific).
AD_NESTED_GROUP = "(memberOf:1.2.840.113556.1.4.1941:={group})"
MAX_USERNAME = 150


class LDAPBackend(BaseBackend):
    def configuration(self):
        return ldap_config.effective()

    # -- connections (the tests replace them with a fake server) ------------------

    def make_server(self, cfg):
        uri = cfg["server_uri"]
        tls = None
        if uri.lower().startswith("ldaps://") or cfg.get("start_tls"):
            tls = Tls(
                validate=ssl.CERT_REQUIRED if cfg.get("verify_tls", True) else ssl.CERT_NONE,
                ca_certs_file=cfg.get("ca_certs_file") or None,
            )
        return Server(uri, use_ssl=uri.lower().startswith("ldaps://"), tls=tls, get_info=NONE, connect_timeout=5)

    def connect(self, server, cfg, user=None, password=None):
        """Connection with the bind done. Raises LDAPException if something goes wrong."""
        conn = Connection(server, user=user, password=password, raise_exceptions=True, receive_timeout=10)
        conn.open()
        if cfg.get("start_tls") and not cfg["server_uri"].lower().startswith("ldaps://"):
            conn.start_tls()
        conn.bind()
        return conn

    # -- logic ------------------------------------------------------------------------

    def authenticate(self, request, username=None, password=None, **kwargs):
        cfg = self.configuration()
        # An empty password must never be tried: many servers treat it as an anonymous bind, which succeeds.
        if not cfg or not username or not password:
            return None
        username = username.strip()
        if not username or len(username) > MAX_USERNAME or "\x00" in username or "\x00" in password:
            return None
        try:
            entry = self.find_and_verify(cfg, username, password)
        except (LDAPException, OSError) as error:
            log.warning("LDAP: sign-in of %r failed: %s", username, error)
            return None
        if entry is None:
            return None
        return self.user_for(cfg, entry)

    def search_filter(self, cfg, username):
        found = cfg["user_filter"].format(username=escape_filter_chars(username))
        if cfg.get("require_group"):
            template = cfg.get("group_filter") or AD_NESTED_GROUP
            found = f"(&{found}{template.format(group=escape_filter_chars(cfg['require_group']))})"
        return found

    def search_user(self, conn, cfg, username):
        """The entries matching `username` (at most two: more than one means the filter is ambiguous)."""
        conn.search(cfg["search_base"], self.search_filter(cfg, username), SUBTREE,
                    attributes=[cfg["username_attr"], "givenName", "sn", "mail"], size_limit=2)
        return [r for r in conn.response or [] if r.get("type") == "searchResEntry"]

    def find_and_verify(self, cfg, username, password):
        """(dn, attributes) of the user if they exist, are in the required group and the password is right."""
        server = self.make_server(cfg)
        service = self.connect(server, cfg, cfg.get("bind_dn") or None, cfg.get("bind_password") or None)
        try:
            results = self.search_user(service, cfg, username)
        finally:
            service.unbind()
        if len(results) != 1:  # none, or ambiguous: better to refuse
            if len(results) > 1:
                log.warning("LDAP: the filter found more than one user for %r", username)
            return None
        dn = results[0]["dn"]
        attrs = results[0].get("attributes") or {}
        verify = self.connect(server, cfg, dn, password)  # fails with wrong credentials
        verify.unbind()
        return dn, attrs

    # -- configuration test (from the admin panel) -----------------

    @staticmethod
    def explain(error) -> str:
        """A hint for the error in the user's language, followed by the technical message."""
        if isinstance(error, (LDAPInvalidCredentialsResult, LDAPBindError)):
            hint = _("Credenziali non accettate dal server.")
        elif isinstance(error, (LDAPSocketOpenError, LDAPSocketReceiveError, OSError)):
            hint = _("Il server non risponde: controlla indirizzo, porta e rete.")
        elif "ssl" in type(error).__name__.lower() or "tls" in type(error).__name__.lower() or "certificate" in str(error).lower():
            hint = _("Problema di TLS o del certificato.")
        else:
            hint = ""
        return (hint + " " if hint else "") + f"({type(error).__name__}: {error})"

    def diagnose(self, cfg, test_username="", test_password=""):
        """
        Tests the configuration step by step, without saving anything or creating users.
        Returns a list of {ok, label, detail}; it stops at the first step that fails.
        """
        steps = []

        def step(ok, label, detail=""):
            steps.append({"ok": ok, "label": label, "detail": detail})
            return ok

        server = self.make_server(cfg)
        who = cfg.get("bind_dn") or None
        try:
            service = self.connect(server, cfg, who, cfg.get("bind_password") or None)
        except (LDAPException, OSError) as error:
            step(False, _("Connessione al server e accesso dell'account di servizio"), self.explain(error))
            return steps
        step(True, _("Connessione al server e accesso dell'account di servizio"),
             _("Account di servizio: {dn}").format(dn=who) if who else _("Accesso anonimo (nessun account di servizio)."))
        try:
            try:
                service.search(cfg["search_base"], "(objectClass=*)", BASE, attributes=[], size_limit=1)
            except (LDAPException, OSError) as error:
                step(False, _("Lettura della base di ricerca"), self.explain(error))
                return steps
            step(True, _("Lettura della base di ricerca"), cfg["search_base"])
            if not test_username:
                return steps
            try:
                found = self.search_user(service, cfg, test_username.strip())
            except (LDAPException, OSError, KeyError, IndexError, ValueError) as error:
                step(False, _("Ricerca dell'utente di prova"), self.explain(error))
                return steps
        finally:
            service.unbind()
        label = _("Ricerca dell'utente di prova")
        if not found:
            hint = _("Nessun utente trovato: controlla il filtro utente e la base di ricerca.")
            if cfg.get("require_group"):
                hint += " " + _("Oppure l'utente non appartiene al gruppo richiesto.")
            step(False, label, hint)
            return steps
        if len(found) > 1:
            step(False, label, _("Il filtro trova più di un utente: va reso più preciso."))
            return steps
        attrs = found[0].get("attributes") or {}
        name = f"{self.first(attrs.get('givenName'))} {self.first(attrs.get('sn'))}".strip()
        step(True, label, " · ".join(p for p in (found[0]["dn"], name, self.first(attrs.get("mail"))) if p))
        if not test_password:
            return steps
        try:
            self.connect(server, cfg, found[0]["dn"], test_password).unbind()
        except (LDAPException, OSError) as error:
            step(False, _("Accesso con la password dell'utente"), self.explain(error))
            return steps
        step(True, _("Accesso con la password dell'utente"), _("La password è accettata dal server."))
        return steps

    @staticmethod
    def first(value):
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ""
        return str(value or "").strip()

    def user_for(self, cfg, entry):
        _dn, attrs = entry
        login = self.first(attrs.get(cfg["username_attr"])).lower()
        if not login:
            log.warning("LDAP: the user found has no %s attribute", cfg["username_attr"])
            return None
        User = get_user_model()
        user = User.objects.filter(**{f"{User.USERNAME_FIELD}__iexact": login}).first()
        if user and user.has_usable_password():
            # A local account with its own password cannot be "taken over" with the directory password.
            log.warning("LDAP: %r is a local user with a password: sign-in refused", login)
            return None
        if user is None:
            if not cfg.get("create_users", True):
                return None
            user = User(**{User.USERNAME_FIELD: login})
            user.set_unusable_password()
        user.first_name = self.first(attrs.get("givenName"))[:150]
        user.last_name = self.first(attrs.get("sn"))[:150]
        user.email = self.first(attrs.get("mail"))[:254]
        user.save()
        return user if self.user_can_authenticate(user) else None

    @staticmethod
    def user_can_authenticate(user):
        return getattr(user, "is_active", True)

    def get_user(self, user_id):
        User = get_user_model()
        user = User.objects.filter(pk=user_id).first()
        return user if user and self.user_can_authenticate(user) else None
