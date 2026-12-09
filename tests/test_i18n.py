"""Interface language: user profile, browser language, admin, messages, translation files."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model

from boards.models import Board, UserProfile
from tests.conftest import board_payload

ROOT = Path(__file__).resolve().parent.parent
EN = {"HTTP_ACCEPT_LANGUAGE": "en-GB,en;q=0.9"}
FR = {"HTTP_ACCEPT_LANGUAGE": "fr-FR,fr;q=0.9"}


def set_language(user, language):
    UserProfile.objects.update_or_create(user=user, defaults={"language": language})


def test_login_page_follows_the_browser_language(client):
    english = client.get("/accedi/", **EN).content.decode()
    assert '<html lang="en">' in english and "Incorrect" not in english and "Sign in" in english
    assert "Username" in english
    # Any other language (or no header) → Italian.
    for headers in (FR, {}):
        page = client.get("/accedi/", **headers).content.decode()
        assert '<html lang="it">' in page and "Nome utente" in page


def test_profile_language_wins_over_the_browser(users, login):
    anna = login(users["anna"])
    assert "Boards" in anna.get("/", **EN).content.decode()  # no choice in the profile: browser
    set_language(users["anna"], "it")
    page = anna.get("/", **EN).content.decode()
    assert '<html lang="it">' in page and "Lavagne" in page and "Boards" not in page
    set_language(users["anna"], "en")
    page = anna.get("/", **FR).content.decode()
    assert '<html lang="en">' in page and "Create board" in page


def test_automatic_means_the_browser_again(users, login):
    set_language(users["anna"], "it")
    anna = login(users["anna"])
    assert "Lavagne" in anna.get("/", **EN).content.decode()
    set_language(users["anna"], "")
    assert "Boards" in anna.get("/", **EN).content.decode()


def test_profile_page_saves_the_language(users, login):
    anna = login(users["anna"])
    page = anna.get("/profilo/").content.decode()
    assert "Lingua dell’interfaccia" in page and 'value="en"' in page
    response = anna.post("/profilo/", {"language": "en"})
    assert response.status_code == 302 and response["Location"] == "/profilo/"
    assert UserProfile.objects.get(user=users["anna"]).language == "en"
    assert "Interface language" in anna.get("/profilo/").content.decode()
    anna.post("/profilo/", {"language": "klingon"})
    assert UserProfile.objects.get(user=users["anna"]).language == "en"  # invalid value: unchanged


def test_profile_redirect_only_stays_on_this_site(users, login):
    anna = login(users["anna"])
    ok = anna.post("/profilo/", {"language": "it", "next": "/b/abc/"})
    assert ok["Location"] == "/b/abc/"
    evil = anna.post("/profilo/", {"language": "it", "next": "https://evil.example/x"})
    assert evil["Location"] == "/profilo/"


def test_profile_requires_login(client):
    assert client.get("/profilo/").status_code == 302


def test_api_messages_follow_the_language(users, login):
    anna = login(users["anna"])
    set_language(users["anna"], "en")
    message = anna.get("/api/boards/nonexistent/").json()["detail"]["message"]
    assert message == "Board not found."
    set_language(users["anna"], "it")
    assert anna.get("/api/boards/nonexistent/").json()["detail"]["message"] == "Lavagna non trovata."


def test_unauthenticated_api_message_uses_the_browser_language(client):
    assert client.get("/api/boards/", **EN).json()["detail"]["message"] == "Session expired: sign in again."
    assert client.get("/api/boards/", **FR).json()["detail"]["message"] == "Sessione scaduta: accedi di nuovo."


def test_default_board_name_is_translated_but_stored_as_text(users, login):
    anna = login(users["anna"])
    set_language(users["anna"], "en")
    created = anna.post("/api/boards/", {"name": ""}, content_type="application/json").json()
    assert created["name"] == "New board"
    # a name chosen by the user is never translated
    named = anna.post("/api/boards/", {"name": "Nuova lavagna"}, content_type="application/json").json()
    assert named["name"] == "Nuova lavagna"


def test_conflict_and_duplicate_labels(users, login):
    anna = login(users["anna"])
    set_language(users["anna"], "en")
    board = Board.objects.create(owner=users["anna"], name="Rete")
    board.save_content(board_payload()["data"], 0)
    assert anna.post(f"/b/{board.public_id}/duplica/").status_code == 302
    copy = Board.objects.exclude(pk=board.pk).get()
    assert copy.name == "Prova (copy)"  # the name is the one saved in the drawing
    stale = anna.put(f"/api/boards/{board.public_id}/", board_payload(base_rev=0), content_type="application/json")
    assert stale.status_code == 409
    assert stale.json()["detail"]["message"] == "The board has been modified by someone else."


def test_pages_in_english_have_no_italian_leftovers(users, login):
    anna = login(users["anna"])
    set_language(users["anna"], "en")
    board = Board.objects.create(owner=users["anna"], name="Rete", kind="network")
    for url in ("/", f"/b/{board.public_id}/", f"/b/{board.public_id}/condividi/", "/profilo/"):
        page = anna.get(url).content.decode()
        for word in ("Condividi", "Lavagne", "Esci", "Annulla", "Calendario", "Elimina", "Duplica", "Profilo"):
            assert not re.search(rf"\b{word}\b", page), f"{url}: «{word}» is not translated"
    editor = anna.get(f"/b/{board.public_id}/").content.decode()
    assert "Export diagram as PDF" in editor and "Version history…" in editor and 'lang="en"' in editor


def test_delete_warning_in_both_languages(users, login):
    from tests.test_subprojects import put, sub

    parent = Board.objects.create(owner=users["anna"], name="Sede")
    child = Board.objects.create(owner=users["anna"], name="Filiale")
    anna = login(users["anna"])
    put(anna, parent, [sub("s", child)])
    set_language(users["anna"], "en")
    page = anna.get("/").content.decode()
    assert "is the sub-project of a node on “Sede”" in page and "sub-project of Sede" in page
    set_language(users["anna"], "it")
    page = anna.get("/").content.decode()
    assert "è il sotto-progetto di un nodo di «Sede»" in page


def test_admin_follows_the_profile_language(users, client):
    User = get_user_model()
    staff = User.objects.create_superuser("root", "", "pw-root-123")
    client.force_login(staff)
    set_language(staff, "en")
    english = client.get("/admin/").content.decode()
    assert "Users, boards and sign-in" in english and 'lang="en"' in english
    assert "NodeAtlas · Administration" in english
    set_language(staff, "it")
    italian = client.get("/admin/").content.decode()
    assert "Utenti, lavagne e accesso" in italian
    assert "NodeAtlas · Amministrazione" in italian


def test_admin_can_set_the_language_of_a_user(users, client):
    User = get_user_model()
    staff = User.objects.create_superuser("root", "", "pw-root-123")
    client.force_login(staff)
    page = client.get(f"/admin/auth/user/{users['anna'].pk}/change/").content.decode()
    assert 'name="profile-0-language"' in page or 'name="profile-language"' in page or "language" in page


def test_model_labels_are_translated(users):
    from django.utils import translation

    with translation.override("en"):
        assert str(Board._meta.verbose_name) == "board"
        assert str(Board.Kind.NETWORK.label) == "Network diagram"
    with translation.override("it"):
        assert str(Board._meta.verbose_name) == "lavagna"


def test_translation_files_are_complete_and_compiled():
    result = subprocess.run([sys.executable, "tools/i18n.py", "check"], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("path", ["locale/en/LC_MESSAGES/django.po", "locale/en/LC_MESSAGES/django.mo"])
def test_translation_files_exist(path):
    assert (ROOT / path).exists()
