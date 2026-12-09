"""LDAP sign-in tested against a fake server (ldap3 MOCK_SYNC): it does not verify a real Active Directory."""

import pytest
from django.contrib.auth import authenticate, get_user_model
from ldap3 import MOCK_SYNC, Connection, Server
from ldap3.core.exceptions import LDAPSocketOpenError

from boards.ldap_auth import LDAPBackend

BASE = "dc=ente,dc=local"
BACKEND = "tests.test_ldap.FakeLDAPBackend"


class FakeLDAPBackend(LDAPBackend):
    server = None
    down = False
    connections = 0

    def make_server(self, cfg):
        return FakeLDAPBackend.server

    def connect(self, server, cfg, user=None, password=None):
        FakeLDAPBackend.connections += 1
        if FakeLDAPBackend.down:
            raise LDAPSocketOpenError("server spento")
        conn = Connection(server, user=user, password=password, client_strategy=MOCK_SYNC, raise_exceptions=True)
        conn.bind()
        return conn


def person(conn, cn, login, password, *, groups=(), given="Mario", surname="Rossi", mail=None):
    conn.strategy.add_entry(f"cn={cn},ou=utenti,{BASE}", {
        "objectClass": "person", "sAMAccountName": login, "userPrincipalName": f"{login}@ente.local",
        "givenName": given, "sn": surname, "mail": mail or f"{login}@ente.local",
        "userPassword": password, "memberOf": [f"cn={g},ou=gruppi,{BASE}" for g in groups],
    })


@pytest.fixture
def directory(settings, db):
    server = Server("finto")
    seed = Connection(server, user=f"cn=servizio,{BASE}", password="segreta", client_strategy=MOCK_SYNC)
    seed.strategy.add_entry(f"cn=servizio,{BASE}", {"objectClass": "person", "userPassword": "segreta"})
    person(seed, "Mario Rossi", "mrossi", "pw-mario", groups=["nodeatlas"])
    person(seed, "Luisa Bianchi", "lbianchi", "pw-luisa", given="Luisa", surname="Bianchi")
    seed.bind()
    FakeLDAPBackend.server, FakeLDAPBackend.down, FakeLDAPBackend.connections = server, False, 0
    settings.AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend", BACKEND]
    settings.LDAP_AUTH = {
        "server_uri": "ldaps://finto", "bind_dn": f"cn=servizio,{BASE}", "bind_password": "segreta", "search_base": BASE,
        "user_filter": "(|(sAMAccountName={username})(userPrincipalName={username}))", "username_attr": "sAMAccountName",
        "require_group": "", "group_filter": "(memberOf={group})", "create_users": True,
    }
    return settings.LDAP_AUTH


def test_first_login_creates_the_user_without_a_local_password(directory):
    user = authenticate(username="mrossi", password="pw-mario")
    assert user is not None and user.username == "mrossi"
    assert (user.first_name, user.last_name, user.email) == ("Mario", "Rossi", "mrossi@ente.local")
    assert not user.has_usable_password() and not user.is_staff and not user.is_superuser
    assert authenticate(username="mrossi", password="pw-mario").pk == user.pk  # next time: the same user


def test_login_with_upn_and_any_case(directory):
    assert authenticate(username="mrossi@ente.local", password="pw-mario").username == "mrossi"
    assert get_user_model().objects.count() == 1
    assert authenticate(username="MRossi", password="pw-mario").username == "mrossi"  # directories ignore case; no second user
    assert get_user_model().objects.count() == 1


def test_wrong_or_empty_password_and_unknown_user(directory):
    assert authenticate(username="mrossi", password="sbagliata") is None
    FakeLDAPBackend.connections = 0
    assert authenticate(username="mrossi", password="") is None  # never tried: an empty password can be an anonymous bind
    assert FakeLDAPBackend.connections == 0
    assert authenticate(username="nessuno", password="pw-mario") is None
    assert not get_user_model().objects.exists()


def test_filter_injection_is_neutralised(directory):
    assert authenticate(username="*", password="pw-mario") is None
    assert authenticate(username="*)(sAMAccountName=*", password="pw-mario") is None
    assert authenticate(username="mrossi)(|(sn=*", password="pw-mario") is None


def test_required_group(directory):
    directory["require_group"] = f"cn=nodeatlas,ou=gruppi,{BASE}"
    assert authenticate(username="mrossi", password="pw-mario") is not None
    assert authenticate(username="lbianchi", password="pw-luisa") is None  # right password, not in the group
    assert not get_user_model().objects.filter(username="lbianchi").exists()


def test_local_account_with_a_password_cannot_be_taken_over(directory, users):
    get_user_model().objects.create_user("mrossi", password="locale-password-lunga")
    assert authenticate(username="mrossi", password="pw-mario") is None  # directory password does not open the local account
    assert authenticate(username="mrossi", password="locale-password-lunga") is not None  # the local one still works


def test_users_can_be_limited_to_those_created_by_the_admin(directory):
    directory["create_users"] = False
    assert authenticate(username="mrossi", password="pw-mario") is None
    pre = get_user_model().objects.create_user("mrossi")
    pre.set_unusable_password()
    pre.save()
    assert authenticate(username="mrossi", password="pw-mario").pk == pre.pk


def test_disabled_user_is_refused(directory):
    authenticate(username="mrossi", password="pw-mario")
    get_user_model().objects.filter(username="mrossi").update(is_active=False)
    assert authenticate(username="mrossi", password="pw-mario") is None


def test_directory_down_does_not_break_local_accounts(directory, users):
    FakeLDAPBackend.down = True
    assert authenticate(username="mrossi", password="pw-mario") is None
    assert authenticate(username="anna", password="pw-annaannaanna") is not None


def test_login_page_with_ldap(directory, client):
    response = client.post("/accedi/", {"username": "mrossi", "password": "pw-mario"})
    assert response.status_code == 302
    assert client.get("/").status_code == 200


def test_backend_is_off_without_configuration(settings, db):
    settings.LDAP_AUTH = None
    assert LDAPBackend().authenticate(None, username="mrossi", password="pw-mario") is None


def test_settings_from_the_environment(monkeypatch):
    """The .env variables go through the same builder as the panel: names, defaults and trimming."""
    import importlib
    import os

    import config.settings as project_settings

    for name in [k for k in os.environ if k.startswith("LDAP_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("LDAP_SERVER_URI", " ldaps://dc01 ")
    monkeypatch.setenv("LDAP_SEARCH_BASE", BASE)
    monkeypatch.setenv("LDAP_BIND_PASSWORD", "segreta")
    monkeypatch.setenv("LDAP_VERIFY_TLS", "")  # docker compose passes unset variables as ''
    monkeypatch.setenv("LDAP_CREATE_USERS", "no")
    try:
        cfg = importlib.reload(project_settings).LDAP_AUTH
    finally:
        monkeypatch.undo()
        importlib.reload(project_settings)
    assert cfg == {
        "server_uri": "ldaps://dc01", "bind_dn": "", "bind_password": "segreta", "search_base": BASE,
        "user_filter": "(|(sAMAccountName={username})(userPrincipalName={username}))", "username_attr": "sAMAccountName",
        "start_tls": False, "verify_tls": True, "ca_certs_file": "", "require_group": "", "group_filter": "",
        "create_users": False,
    }
