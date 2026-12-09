import pytest
from django.contrib.staticfiles import finders

from boards.models import Board, BoardMember


@pytest.fixture
def board(users):
    return Board.objects.create(owner=users["anna"], name="Lavagna di Anna")


def test_pages_redirect_to_login(client, board):
    for url in ("/", f"/b/{board.public_id}/", f"/b/{board.public_id}/condividi/"):
        response = client.get(url)
        assert response.status_code == 302 and response["Location"].startswith("/accedi/")


def test_login_and_logout(client, users):
    assert client.post("/accedi/", {"username": "anna", "password": "sbagliata"}).status_code == 200
    ok = client.post("/accedi/", {"username": "anna", "password": "pw-annaannaanna"})
    assert ok.status_code == 302 and ok["Location"] == "/"
    assert client.post("/esci/").status_code == 302
    assert client.get("/").status_code == 302


def test_list_shows_owned_and_shared(users, login, board):
    Board.objects.create(owner=users["bruno"], name="Lavagna di Bruno")
    Board.objects.create(owner=users["bruno"], name="Segreta")
    BoardMember.objects.create(board=Board.objects.get(name="Lavagna di Bruno"), user=users["anna"], role="viewer")
    html = login(users["anna"]).get("/").content.decode()
    assert "Lavagna di Anna" in html and "Lavagna di Bruno" in html and "Segreta" not in html


def test_create_from_list_redirects_to_editor(users, login):
    response = login(users["anna"]).post("/", {"name": "Nuova", "kind": "backup"})
    board = Board.objects.get(name="Nuova")
    assert response.status_code == 302 and response["Location"] == f"/b/{board.public_id}/"
    assert board.owner == users["anna"]


def test_editor_page_has_config_and_assets(users, login, board):
    html = login(users["anna"]).get(f"/b/{board.public_id}/").content.decode()
    assert 'id="board-config"' in html and board.public_id in html and "/static/js/main.js" in html
    assert "NodeAtlas" in html and '"appName": "NodeAtlas"' in html
    for path in ("js/main.js", "css/tokens.css", "css/pages.css"):
        assert finders.find(path), path


def test_editor_404_for_strangers_and_readonly_flag_for_viewers(users, login, board):
    assert login(users["bruno"]).get(f"/b/{board.public_id}/").status_code == 404
    BoardMember.objects.create(board=board, user=users["bruno"], role="viewer")
    html = login(users["bruno"]).get(f"/b/{board.public_id}/").content.decode()
    assert '"canEdit": false' in html and "sola lettura" in html


def test_sharing_flow(users, login, board):
    client = login(users["anna"])
    url = f"/b/{board.public_id}/condividi/"
    assert client.get(url).status_code == 200
    client.post(url, {"action": "add", "username": "bruno", "role": "editor"})
    member = BoardMember.objects.get(board=board, user=users["bruno"])
    assert member.role == "editor"
    client.post(url, {"action": "change", "member": member.pk, "role": "viewer"})
    member.refresh_from_db()
    assert member.role == "viewer"
    client.post(url, {"action": "add", "username": "nessuno", "role": "viewer"})
    client.post(url, {"action": "add", "username": "anna", "role": "viewer"})  # owner: ignored
    assert board.members.count() == 1
    client.post(url, {"action": "remove", "member": member.pk})
    assert board.members.count() == 0


def test_only_owner_manages_sharing_and_deletes(users, login, board):
    BoardMember.objects.create(board=board, user=users["bruno"], role="editor")
    client = login(users["bruno"])
    assert client.get(f"/b/{board.public_id}/condividi/").status_code == 404
    assert client.post(f"/b/{board.public_id}/elimina/").status_code == 404
    assert Board.objects.filter(pk=board.pk).exists()
    assert login(users["anna"]).post(f"/b/{board.public_id}/elimina/").status_code == 302
    assert not Board.objects.filter(pk=board.pk).exists()


def test_admin_is_reachable_by_superuser(client, users):
    from django.contrib.auth import get_user_model
    admin = get_user_model().objects.create_superuser("root", password="pw-rootrootroot")
    client.force_login(admin)
    assert client.get("/admin/boards/board/").status_code == 200
    assert client.get("/admin/boards/board/add/").status_code == 200


def test_create_network_board_from_list(users, login):
    response = login(users["anna"]).post("/", {"name": "Rete sede", "kind": "network"})
    board = Board.objects.get(name="Rete sede")
    assert board.kind == "network" and response.status_code == 302
    html = login(users["anna"]).get(f"/b/{board.public_id}/").content.decode()
    assert '"kind": "network"' in html


def test_kind_must_be_chosen_explicitly(users, login):
    anna = login(users["anna"])
    for data in ({"name": "Strana", "kind": "boh"}, {"name": "Senza tipo"}):
        response = anna.post("/", data)
        assert response.status_code == 302 and response["Location"] == "/"
    assert not Board.objects.filter(name__in=["Strana", "Senza tipo"]).exists()
    assert "Scegli il tipo" in anna.get("/").content.decode()


def test_editor_config_has_the_board_url_template(users, login):
    from boards.models import Board

    board = Board.objects.create(owner=users["anna"], name="Rete", kind="network")
    page = login(users["anna"]).get(f"/b/{board.public_id}/").content.decode()
    assert "__ID__" in page and "/b/__ID__/" in page.replace("\\u002F", "/")


def test_logo_draws_the_first_part_of_the_name_in_bold():
    from boards.context_processors import logo_parts

    assert logo_parts("NodeAtlas") == ("Node", "Atlas")
    assert logo_parts("ACME-Infra") == ("ACME", "-Infra")
    assert logo_parts("rete") == ("", "rete")


def test_source_code_link_on_sign_in_and_in_the_user_menu(client, users, login, settings):
    """AGPL-3.0, section 13: the users of an installation can get its source code."""
    default = settings.SOURCE_CODE_URL
    assert default.startswith("https://")
    assert f'href="{default}"' in client.get("/accedi/").content.decode()
    settings.SOURCE_CODE_URL = "https://example.org/fork"
    html = login(users["anna"]).get("/").content.decode()
    assert 'href="https://example.org/fork"' in html and "Codice sorgente" in html
