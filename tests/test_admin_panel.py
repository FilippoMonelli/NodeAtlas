"""Admin panel: LDAP configuration from the interface (encryption, connection test) and user management."""

import pytest
from django.contrib.auth import authenticate, get_user_model
from ldap3 import MOCK_SYNC, Connection

from boards import crypto, ldap_config
from boards import ldap_admin
from boards.models import LDAPSettings
from tests.test_ldap import BACKEND, BASE, FakeLDAPBackend, directory, person  # noqa: F401  (directory is a fixture)

pytestmark = pytest.mark.django_db
User = get_user_model()
URL = "/admin/boards/ldapsettings/"


@pytest.fixture
def root(client):
    user = User.objects.create_superuser("root", "root@ente.local", "pw-root-123456")
    client.force_login(user)
    return user


def form_data(**over):
    data = {
        "enabled": "on", "server_uri": "ldaps://finto", "bind_dn": f"cn=servizio,{BASE}", "bind_password": "segreta",
        "search_base": BASE, "user_filter": "", "username_attr": "", "require_group": "", "group_filter": "",
        "verify_tls": "on", "create_users": "on", "ca_certs_file": "", "test_username": "", "test_password": "",
    }
    data.update(over)
    return {k: v for k, v in data.items() if v is not None}


# ------------------------------------------------------------------ encryption
def test_crypto_roundtrip_and_tampering(settings):
    token = crypto.encrypt("segreta")
    assert token.startswith("v1:") and "segreta" not in token
    assert crypto.decrypt(token) == "segreta"
    assert crypto.decrypt("") == "" and crypto.encrypt("") == ""
    assert crypto.decrypt(token[:-4] + "AAAA") is None
    assert crypto.decrypt("in chiaro") is None


def test_crypto_needs_the_same_key(settings, monkeypatch):
    token = crypto.encrypt("segreta")
    settings.SECRET_KEY = "un-altra-chiave"
    assert crypto.decrypt(token) is None
    monkeypatch.setenv("DJANGO_FIELD_KEY", "chiave-dedicata")
    other = crypto.encrypt("x")
    settings.SECRET_KEY = "ancora-un-altra"
    assert crypto.decrypt(other) == "x"  # with DJANGO_FIELD_KEY the SECRET_KEY does not matter


# ------------------------------------------------------------------ where the configuration comes from
def test_env_is_the_fallback_and_the_panel_takes_over(settings):
    settings.LDAP_AUTH = {"server_uri": "ldap://env", "search_base": BASE, "bind_password": "da-env"}
    assert ldap_config.effective()["server_uri"] == "ldap://env"
    LDAPSettings.objects.create(server_uri="ldaps://pannello", search_base="dc=x", bind_password_enc=crypto.encrypt("da-pannello"))
    cfg = ldap_config.effective()
    assert cfg["server_uri"] == "ldaps://pannello" and cfg["bind_password"] == "da-pannello"
    assert cfg["user_filter"].startswith("(|(sAMAccountName=") and cfg["username_attr"] == "sAMAccountName"


def test_panel_can_switch_ldap_off_even_if_env_sets_it(settings):
    settings.LDAP_AUTH = {"server_uri": "ldap://env", "search_base": BASE}
    LDAPSettings.objects.create(enabled=False, server_uri="ldaps://x", search_base="dc=x")
    assert ldap_config.effective() is None


def test_incomplete_or_missing_configuration_is_off(settings):
    settings.LDAP_AUTH = None
    assert ldap_config.effective() is None
    LDAPSettings.objects.create(server_uri="ldaps://x", search_base="")
    assert ldap_config.effective() is None


def test_login_uses_the_configuration_saved_in_the_panel(directory, settings):
    settings.LDAP_AUTH = None  # no .env
    assert authenticate(username="mrossi", password="pw-mario") is None
    LDAPSettings.objects.create(server_uri="ldaps://finto", bind_dn=f"cn=servizio,{BASE}", search_base=BASE,
                                bind_password_enc=crypto.encrypt("segreta"))
    assert authenticate(username="mrossi", password="pw-mario").username == "mrossi"
    LDAPSettings.objects.update(enabled=False)
    assert authenticate(username="lbianchi", password="pw-luisa") is None


# ------------------------------------------------------------------ configuration page
def test_page_is_for_superusers_only(client, users):
    assert client.get(URL).status_code == 302  # anonimo → accesso
    client.force_login(users["anna"])
    assert client.get(URL).status_code == 302  # normal user: not staff
    staff = User.objects.create_user("staff", password="pw-staff-12345", is_staff=True)
    client.force_login(staff)
    assert client.get(URL).status_code == 403
    assert "ldapsettings" not in client.get("/admin/").content.decode()


def test_page_shows_the_env_values_without_the_password(root, settings, client):
    settings.LDAP_AUTH = {"server_uri": "ldaps://dc01", "search_base": BASE, "bind_dn": "svc", "bind_password": "da-env-segreta"}
    html = client.get(URL).content.decode()
    assert "ldaps://dc01" in html and "da-env-segreta" not in html and "file .env" in html
    assert "Una password è salvata" in html


def test_save_creates_the_row_with_an_encrypted_password(root, client):
    response = client.post(URL, form_data(), follow=True)
    assert response.status_code == 200 and "Configurazione salvata" in response.content.decode()
    row = LDAPSettings.objects.get()
    assert row.bind_password_enc.startswith("v1:") and "segreta" not in row.bind_password_enc
    assert crypto.decrypt(row.bind_password_enc) == "segreta" and row.updated_by == root
    page = client.get(URL).content.decode()
    assert "segreta" not in page and "ldaps://finto" in page and "salvata qui" in page


def test_blank_password_keeps_the_saved_one_and_clear_removes_it(root, client):
    client.post(URL, form_data())
    client.post(URL, form_data(bind_password="", search_base="dc=altra"))
    row = LDAPSettings.objects.get()
    assert crypto.decrypt(row.bind_password_enc) == "segreta" and row.search_base == "dc=altra"
    client.post(URL, form_data(bind_password="", clear_bind_password="on"))
    assert LDAPSettings.objects.get().bind_password_enc == ""


def test_first_save_keeps_the_password_from_env(root, client, settings):
    settings.LDAP_AUTH = {"server_uri": "ldaps://dc01", "search_base": BASE, "bind_password": "da-env"}
    client.post(URL, form_data(bind_password=""))
    assert crypto.decrypt(LDAPSettings.objects.get().bind_password_enc) == "da-env"


def test_unreadable_saved_password_is_reported(root, client, settings):
    original = settings.SECRET_KEY
    settings.SECRET_KEY = "chiave-di-prima"
    token = crypto.encrypt("p")
    settings.SECRET_KEY = original
    LDAPSettings.objects.create(server_uri="ldaps://x", search_base="dc=x", bind_password_enc=token)
    assert "non si riesce più a leggere" in client.get(URL).content.decode()


@pytest.mark.parametrize("over,field", [
    ({"server_uri": "http://sbagliato"}, "server_uri"),
    ({"server_uri": ""}, "server_uri"),
    ({"search_base": ""}, "search_base"),
    ({"user_filter": "(uid=nessuno)"}, "user_filter"),
    ({"user_filter": "(uid={username}){0}"}, "user_filter"),
    ({"group_filter": "(member={user})"}, "group_filter"),
])
def test_invalid_values_are_rejected(root, client, over, field):
    response = client.post(URL, form_data(**over))
    assert response.status_code == 200 and not LDAPSettings.objects.exists()
    assert response.context["form"].errors.get(field)


def test_disabled_configuration_can_be_saved_incomplete(root, client):
    client.post(URL, form_data(enabled=None, server_uri="", search_base=""))
    assert LDAPSettings.objects.get().enabled is False


def test_save_is_logged_without_values(root, client):
    from django.contrib.admin.models import LogEntry

    client.post(URL, form_data())
    entry = LogEntry.objects.get()
    assert "segreta" not in entry.change_message and "ldaps://finto" not in entry.change_message


# ------------------------------------------------------------------ connection test
@pytest.fixture
def fake(directory, monkeypatch, root):
    monkeypatch.setattr(ldap_admin, "LDAPBackend", FakeLDAPBackend)
    Connection(FakeLDAPBackend.server, client_strategy=MOCK_SYNC).strategy.add_entry(BASE, {"objectClass": "domain"})


def steps(response):
    return [(s["ok"], s["label"]) for s in response.context["steps"]]


def test_connection_test_all_steps_pass(fake, client):
    response = client.post(URL, form_data(_test="1", test_username="mrossi", test_password="pw-mario"))
    result = response.context["steps"]
    assert len(result) == 4 and all(s["ok"] for s in result), result
    assert "mrossi" in result[2]["detail"].lower() and "Mario Rossi" in result[2]["detail"]
    assert not LDAPSettings.objects.exists() and not User.objects.filter(username="mrossi").exists()


def test_connection_test_without_user_stops_after_the_base(fake, client):
    result = client.post(URL, form_data(_test="1")).context["steps"]
    assert [s["ok"] for s in result] == [True, True]


def test_connection_test_wrong_service_password(fake, client):
    result = client.post(URL, form_data(_test="1", bind_password="sbagliata")).context["steps"]
    assert len(result) == 1 and not result[0]["ok"] and "Credenziali non accettate" in result[0]["detail"]


def test_connection_test_server_down(fake, client):
    FakeLDAPBackend.down = True
    result = client.post(URL, form_data(_test="1")).context["steps"]
    assert not result[0]["ok"] and "non risponde" in result[0]["detail"]


def test_connection_test_unknown_user_and_wrong_password_and_group(fake, client):
    unknown = client.post(URL, form_data(_test="1", test_username="nessuno")).context["steps"]
    assert unknown[-1]["ok"] is False and "Nessun utente trovato" in unknown[-1]["detail"]
    bad_pw = client.post(URL, form_data(_test="1", test_username="mrossi", test_password="no")).context["steps"]
    assert bad_pw[-1]["ok"] is False and len(bad_pw) == 4
    group = f"cn=nodeatlas,ou=gruppi,{BASE}"
    in_group = client.post(URL, form_data(_test="1", test_username="mrossi", require_group=group, group_filter="(memberOf={group})")).context["steps"]
    out_group = client.post(URL, form_data(_test="1", test_username="lbianchi", require_group=group, group_filter="(memberOf={group})")).context["steps"]
    assert in_group[-1]["ok"] and not out_group[-1]["ok"] and "gruppo" in out_group[-1]["detail"]


def test_connection_test_uses_the_saved_password_when_blank(fake, client):
    client.post(URL, form_data())
    result = client.post(URL, form_data(_test="1", bind_password="", test_username="mrossi")).context["steps"]
    assert all(s["ok"] for s in result)


def test_connection_test_needs_server_and_base_even_when_off(fake, client):
    response = client.post(URL, form_data(_test="1", enabled=None, server_uri=""))
    assert response.context["steps"] is None and response.context["form"].errors.get("server_uri")


def test_connection_test_never_echoes_passwords(fake, client):
    html = client.post(URL, form_data(_test="1", test_username="mrossi", test_password="pw-mario")).content.decode()
    assert "pw-mario" not in html and 'value="segreta"' not in html


# ------------------------------------------------------------------ users
def test_user_list_shows_origin_state_and_filters(root, client, users):
    ad = User.objects.create_user("ad.user")
    ad.set_unusable_password()
    ad.save()
    User.objects.filter(pk=users["bruno"].pk).update(is_active=False)
    html = client.get("/admin/auth/user/").content.decode()
    assert "Active Directory" in html and "Bloccato" in html and "Locale" in html
    only_ad = client.get("/admin/auth/user/?origin=directory").content.decode()
    assert "ad.user" in only_ad and "anna" not in only_ad.split("result_list")[1]
    only_local = client.get("/admin/auth/user/?origin=local").content.decode()
    assert "ad.user" not in only_local.split("result_list")[1]
    blocked = client.get("/admin/auth/user/?is_active__exact=0").content.decode().split("result_list")[1]
    assert "bruno" in blocked and "anna" not in blocked


def test_user_list_counts_boards(root, client, users):
    from boards.models import Board

    Board.objects.create(owner=users["anna"], name="A")
    Board.objects.create(owner=users["anna"], name="B")
    html = client.get("/admin/auth/user/?q=anna").content.decode()
    assert 'field-boards">2<' in html


def act(client, action, *users):
    return client.post("/admin/auth/user/", {"action": action, "_selected_action": [u.pk for u in users]}, follow=True)


def test_block_and_unblock_users(root, client, users):
    response = act(client, "block_users", users["anna"], users["bruno"])
    assert "Utenti bloccati: 2" in response.content.decode()
    assert not User.objects.get(pk=users["anna"].pk).is_active
    assert client.__class__().login(username="anna", password="pw-annaannaanna") is False
    act(client, "unblock_users", users["anna"])
    assert User.objects.get(pk=users["anna"].pk).is_active


def test_blocking_cuts_an_open_session(root, client, users):
    other = client.__class__()
    other.force_login(users["anna"])
    assert other.get("/").status_code == 200
    act(client, "block_users", users["anna"])
    assert other.get("/").status_code == 302


def test_cannot_block_yourself_or_the_last_admin(root, client, users):
    response = act(client, "block_users", root)
    assert "non si può bloccare da qui" in response.content.decode() and User.objects.get(pk=root.pk).is_active
    second = User.objects.create_superuser("root2", "", "pw-root2-123456")
    act(client, "block_users", root, second)  # your own user is skipped, the other administrator is not
    assert User.objects.get(pk=root.pk).is_active and not User.objects.get(pk=second.pk).is_active


def test_the_last_active_admin_is_protected_from_other_staff(client):
    from django.contrib.auth.models import Permission

    only_admin = User.objects.create_superuser("unico", "", "pw-unico-123456")
    helper = User.objects.create_user("aiuto", password="pw-aiuto-123456", is_staff=True)
    helper.user_permissions.add(*Permission.objects.filter(content_type__app_label="auth", content_type__model="user"))
    client.force_login(helper)
    response = act(client, "block_users", only_admin)
    assert "ultimo amministratore" in response.content.decode() and User.objects.get(pk=only_admin.pk).is_active


def test_cannot_deactivate_yourself_from_the_edit_form(root, client):
    data = {"username": "root", "password": root.password, "first_name": "", "last_name": "", "email": "", "is_staff": "on",
            "is_superuser": "on", "date_joined_0": "2026-01-01", "date_joined_1": "10:00:00",
            "profile-TOTAL_FORMS": "1", "profile-INITIAL_FORMS": "0", "profile-MIN_NUM_FORMS": "0", "profile-MAX_NUM_FORMS": "1",
            "profile-0-language": "", "profile-0-theme": "", "profile-0-phone": "", "profile-0-job_title": "",
            "profile-0-board_view": "list", "profile-0-show_backup": "on", "profile-0-show_network": "on"}
    response = client.post(f"/admin/auth/user/{root.pk}/change/", data, follow=True)
    assert User.objects.get(pk=root.pk).is_active and "non si può bloccare" in response.content.decode()


# ------------------------------------------------------------------ aspetto e lingua
def test_admin_uses_the_app_stylesheet(root, client):
    html = client.get("/admin/").content.decode()
    assert "/static/css/admin.css" in html and "Torna alle lavagne" in html
    from django.contrib.staticfiles import finders

    assert finders.find("css/admin.css")


def test_ldap_page_in_english(root, client):
    from boards.models import UserProfile

    UserProfile.objects.update_or_create(user=root, defaults={"language": "en"})
    html = client.get(URL).content.decode()
    for text in ("Test the connection", "Search base", "Save the configuration", "Back to the boards"):
        assert text in html, text
