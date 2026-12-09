import re

import pytest

from boards.models import Board, BoardMember, UserProfile

pytestmark = pytest.mark.django_db


@pytest.fixture
def mix(users):
    own_backup = Board.objects.create(owner=users["anna"], name="Backup mio", kind="backup")
    own_net = Board.objects.create(owner=users["anna"], name="Rete mia", kind="network")
    other = Board.objects.create(owner=users["bruno"], name="Rete di Bruno", kind="network")
    BoardMember.objects.create(board=other, user=users["anna"], role="viewer")
    Board.objects.create(owner=users["bruno"], name="Segreta", kind="backup")
    return own_backup, own_net, other


def cards(html):
    """{name: hidden?} for each card in the list."""
    found = re.findall(r'<li class="card" data-kind="(\w+)"( hidden)?>.*?<strong>(.*?)</strong>', html, re.S)
    return {name: bool(hidden) for _kind, hidden, name in found}


def test_one_list_with_owned_and_shared(users, login, mix):
    html = login(users["anna"]).get("/").content.decode()
    assert set(cards(html)) == {"Backup mio", "Rete mia", "Rete di Bruno"}
    assert "Segreta" not in html
    # only your own boards have Share/Delete
    own = html.split('data-kind="network"')[2]
    assert "/condividi/" not in own.split("</li>")[0]


def test_defaults_show_everything_as_a_list(users, login, mix):
    html = login(users["anna"]).get("/").content.decode()
    assert 'data-view="list"' in html and not any(cards(html).values())
    assert not UserProfile.objects.filter(user=users["anna"]).exists() or UserProfile.objects.get(user=users["anna"]).board_view == "list"


def test_preferences_are_saved_in_the_profile_and_rendered(users, login, mix):
    anna = login(users["anna"])
    assert anna.post("/profilo/elenco/", {"view": "grid", "backup": "0"}).status_code == 302
    profile = UserProfile.objects.get(user=users["anna"])
    assert (profile.board_view, profile.show_backup, profile.show_network) == ("grid", False, True)
    html = anna.get("/").content.decode()
    assert 'data-view="grid"' in html
    assert cards(html) == {"Backup mio": True, "Rete mia": False, "Rete di Bruno": False}
    # the field that was not sent does not change
    anna.post("/profilo/elenco/", {"network": "0"})
    profile.refresh_from_db()
    assert (profile.board_view, profile.show_backup, profile.show_network) == ("grid", False, False)


def test_both_types_off_gives_an_empty_list_with_a_message(users, login, mix):
    anna = login(users["anna"])
    anna.post("/profilo/elenco/", {"backup": "0", "network": "0"})
    html = anna.get("/").content.decode()
    assert all(cards(html).values())
    assert re.search(r'data-empty="off"(?! hidden)', html) and 'data-empty="none" hidden' in html


def test_one_type_without_boards_and_no_boards_at_all(users, login):
    anna = login(users["anna"])
    assert re.search(r'data-empty="none"(?! hidden)', anna.get("/").content.decode())
    Board.objects.create(owner=users["anna"], name="Solo rete", kind="network")
    anna.post("/profilo/elenco/", {"network": "0"})
    assert re.search(r'data-empty="filtered"(?! hidden)', anna.get("/").content.decode())


def test_preferences_are_per_user(users, login, mix):
    login(users["anna"]).post("/profilo/elenco/", {"view": "grid", "network": "0"})
    html = login(users["bruno"]).get("/").content.decode()
    assert 'data-view="list"' in html and not any(cards(html).values())


def test_invalid_values_are_rejected(users, login):
    anna = login(users["anna"])
    for data in ({"view": "tabella"}, {"backup": "forse"}, {"network": "2"}):
        assert anna.post("/profilo/elenco/", data).status_code == 400
    assert not UserProfile.objects.filter(user=users["anna"]).exists()


def test_endpoint_requires_login_and_post(client, users, login):
    assert client.post("/profilo/elenco/", {"view": "grid"}).status_code == 302
    assert login(users["anna"]).get("/profilo/elenco/").status_code == 405


def test_fetch_gets_204(users, login):
    r = login(users["anna"]).post("/profilo/elenco/", {"view": "grid"}, HTTP_X_REQUESTED_WITH="fetch")
    assert r.status_code == 204


def test_creation_form_has_name_and_explicit_kind_without_default(users, login):
    html = login(users["anna"]).get("/").content.decode()
    panel = html.split('id="newBoard"')[1].split("</form>")[0]
    assert 'name="name"' in panel
    radios = re.findall(r"<input[^>]*name=\"kind\"[^>]*>", panel)
    assert len(radios) == 2 and all("required" in r and "checked" not in r for r in radios)


def test_creating_with_each_kind(users, login):
    anna = login(users["anna"])
    for kind in ("backup", "network"):
        anna.post("/", {"name": f"N-{kind}", "kind": kind})
        assert Board.objects.get(name=f"N-{kind}").kind == kind


def test_english_list_page(users, login, mix):
    html = login(users["anna"]).get("/", HTTP_ACCEPT_LANGUAGE="en").content.decode()
    for text in ("New board", "Grid", "Board type", "Backup diagram", "Network diagram"):
        assert text in html, text


def count_queries(client, url):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as queries:
        assert client.get(url).status_code == 200
    return queries.captured_queries


def add_boards(users, n):
    """n boards of each kind: owned, shared, sub-projects with a visible parent."""
    from boards.models import BoardLink

    for i in range(n):
        parent = Board.objects.create(owner=users["anna"], name=f"P{i}")
        child = Board.objects.create(owner=users["anna"], name=f"C{i}")
        BoardLink.objects.create(parent=parent, child=child, node_id="s")
        shared = Board.objects.create(owner=users["bruno"], name=f"S{i}")
        BoardMember.objects.create(board=shared, user=users["anna"], role="editor")


def test_the_board_list_does_not_query_per_board(users, login):
    client = login(users["anna"])
    add_boards(users, 2)
    few = (len(count_queries(client, "/")), len(count_queries(client, "/api/boards/")))
    add_boards(users, 6)
    assert (len(count_queries(client, "/")), len(count_queries(client, "/api/boards/"))) == few


def test_the_profile_is_read_once_per_page(users, login):
    UserProfile.objects.create(user=users["anna"], theme="dark")
    queries = count_queries(login(users["anna"]), "/")
    assert sum("boards_userprofile" in q["sql"] for q in queries) == 1
