"""Documentation: spaces and sharing, pages, history, conflicts, attachments, safe Markdown, links to boards."""

import pytest

from boards.models import Board
from wiki.markup import Context, references, to_html
from wiki.models import Attachment, Page, PageLink, PageVersion, Space, SpaceMember

def as_user(user):
    """A separate browser for a second person (the `client` fixture is shared with `login`)."""
    from django.test import Client

    other = Client()
    other.force_login(user)
    return other


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32


@pytest.fixture
def space(users):
    return Space.objects.create(owner=users["anna"], name="Spazio di Anna")


def new_page(client, space, title="Restore", body="testo", parent=""):
    return client.post(f"/docs/{space.public_id}/new/", {"title": title, "body": body, "parent": parent})


def edit(client, page, **fields):
    data = {"title": page.title, "body": page.body, "parent": page.parent.slug if page.parent else "", "base_rev": page.rev, **fields}
    return client.post(f"/docs/{page.space.public_id}/pages/{page.slug}/edit/", data)


def network_board(owner, name="Rete", nodes=None):
    board = Board.new(owner, name, "network")
    board.save_content({"name": name, "nodes": nodes or [{"id": "fw1", "type": "firewall", "name": "FW principale"}], "edges": []}, 0)
    return board


# ------------------------------------------------------------------------- access

def test_docs_require_login(client, space):
    assert client.get("/docs/").status_code == 302
    assert client.get(f"/docs/{space.public_id}/").status_code == 302


def test_create_space_and_list(users, login):
    anna = login(users["anna"])
    response = anna.post("/docs/", {"name": "  Manuali  ", "description": "Documenti dei fornitori"})
    space = Space.objects.get()
    assert response["Location"] == f"/docs/{space.public_id}/"
    assert space.name == "Manuali" and space.owner == users["anna"]
    assert "Manuali" in anna.get("/docs/").content.decode()
    anna.post("/docs/", {"name": "   "})
    assert Space.objects.count() == 1


def test_spaces_are_private_until_shared(users, login, space):
    bruno = login(users["bruno"])
    assert "Spazio di Anna" not in bruno.get("/docs/").content.decode()
    assert bruno.get(f"/docs/{space.public_id}/").status_code == 404
    SpaceMember.objects.create(space=space, user=users["bruno"], role="viewer")
    assert bruno.get(f"/docs/{space.public_id}/").status_code == 200
    assert "Spazio di Anna" in bruno.get("/docs/").content.decode()


def test_viewer_reads_but_cannot_write(users, login, client, space):
    anna = login(users["anna"])
    new_page(anna, space)
    page = Page.objects.get()
    SpaceMember.objects.create(space=space, user=users["bruno"], role="viewer")
    client = as_user(users["bruno"])
    assert client.get(f"/docs/{space.public_id}/pages/{page.slug}/").status_code == 200
    assert new_page(client, space, "Altra").status_code == 404
    assert edit(client, page, body="no").status_code == 404
    assert client.post(f"/docs/{space.public_id}/pages/{page.slug}/delete/").status_code == 404
    assert client.post(f"/docs/{space.public_id}/preview/", {"body": "x"}).status_code == 404
    assert Page.objects.get().body == "testo"


def test_editor_writes_but_only_owner_shares_and_deletes(users, login, client, space):
    SpaceMember.objects.create(space=space, user=users["bruno"], role="editor")
    client = as_user(users["bruno"])
    assert new_page(client, space, "Di Bruno").status_code == 302
    assert client.get(f"/docs/{space.public_id}/share/").status_code == 404
    assert client.get(f"/docs/{space.public_id}/settings/").status_code == 404
    assert client.post(f"/docs/{space.public_id}/delete/").status_code == 404
    anna = login(users["anna"])
    anna.post(f"/docs/{space.public_id}/share/", {"action": "add", "username": "carla", "role": "editor"})
    assert SpaceMember.objects.get(user=users["carla"]).role == "editor"
    assert anna.post(f"/docs/{space.public_id}/delete/").status_code == 302
    assert not Space.objects.exists() and not Page.objects.exists()


# ------------------------------------------------------------------------- pages and history

def test_new_page_gets_a_slug_and_a_version(users, login, space):
    anna = login(users["anna"])
    response = new_page(anna, space, "Restore del DB SQL", "# Passi\n1. uno")
    page = Page.objects.get()
    assert page.slug == "restore-del-db-sql" and page.rev == 1
    assert response["Location"] == f"/docs/{space.public_id}/pages/{page.slug}/"
    html = anna.get(response["Location"]).content.decode()
    assert "<h1 id=\"h-passi\">Passi</h1>" in html
    new_page(anna, space, "Restore del DB SQL")
    assert Page.objects.filter(slug="restore-del-db-sql-2").exists()
    assert PageVersion.objects.filter(page=page).count() == 1


def test_save_and_continue_goes_back_to_the_editor(users, login, space):
    anna = login(users["anna"])
    response = anna.post(f"/docs/{space.public_id}/new/", {"title": "Bozza", "body": "", "action": "continue"})
    assert response["Location"] == f"/docs/{space.public_id}/pages/bozza/edit/"


def test_edit_keeps_the_slug_and_records_history(users, login, space):
    anna = login(users["anna"])
    new_page(anna, space, "Prima")
    page = Page.objects.get()
    edit(anna, page, title="Titolo nuovo", body="secondo testo")
    page.refresh_from_db()
    assert page.title == "Titolo nuovo" and page.slug == "prima" and page.rev == 2
    # same author within minutes: one version, updated
    assert PageVersion.objects.filter(page=page).count() == 1
    login(users["anna"])


def test_conflict_keeps_the_text_and_shows_the_differences(users, login, client, space):
    SpaceMember.objects.create(space=space, user=users["bruno"], role="editor")
    anna = login(users["anna"])
    new_page(anna, space, "Condivisa", "riga uno")
    page = Page.objects.get()
    stale_rev = page.rev
    edit(anna, page, body="riga di anna")
    client = as_user(users["bruno"])
    response = client.post(f"/docs/{space.public_id}/pages/{page.slug}/edit/", {"title": page.title, "body": "riga di bruno", "parent": "", "base_rev": stale_rev})
    html = response.content.decode()
    assert response.status_code == 200 and "riga di bruno" in html and "riga di anna" in html
    assert Page.objects.get().body == "riga di anna"
    # the form now carries the current revision: saving again is a deliberate overwrite
    current = Page.objects.get().rev
    assert f'name="base_rev" value="{current}"' in html
    client.post(f"/docs/{space.public_id}/pages/{page.slug}/edit/", {"title": page.title, "body": "riga di bruno", "parent": "", "base_rev": current})
    assert Page.objects.get().body == "riga di bruno"


def test_restore_an_old_version(users, login, client, space):
    SpaceMember.objects.create(space=space, user=users["bruno"], role="editor")
    anna = login(users["anna"])
    new_page(anna, space, "Pagina", "versione uno")
    page = Page.objects.get()
    client = as_user(users["bruno"])
    edit(client, page, body="versione due")
    first = PageVersion.objects.filter(page=page).order_by("id").first()
    view = client.get(f"/docs/{space.public_id}/pages/{page.slug}/history/{first.pk}/").content.decode()
    assert "versione uno" in view and "diff" in view
    client.post(f"/docs/{space.public_id}/pages/{page.slug}/history/{first.pk}/restore/")
    page.refresh_from_db()
    assert page.body == "versione uno" and page.rev == 3
    assert PageVersion.objects.filter(page=page).first().label.startswith("Ripristino")


def test_tree_parents_and_cycles(users, login, space):
    anna = login(users["anna"])
    new_page(anna, space, "Rete")
    new_page(anna, space, "Firewall", parent="rete")
    rete, fw = Page.objects.get(slug="rete"), Page.objects.get(slug="firewall")
    assert fw.parent == rete
    response = edit(anna, rete, parent="firewall")
    assert response.status_code == 200 and Page.objects.get(slug="rete").parent is None
    page = anna.get(f"/docs/{space.public_id}/pages/firewall/").content.decode()
    assert f'href="/docs/{space.public_id}/pages/rete/"' in page
    # deleting a page moves its sub-pages up
    anna.post(f"/docs/{space.public_id}/pages/rete/delete/")
    assert Page.objects.get(slug="firewall").parent is None


def test_search_only_in_visible_spaces(users, login, space):
    anna = login(users["anna"])
    new_page(anna, space, "Backup", "La password del NAS è nel vault")
    other = Space.objects.create(owner=users["bruno"], name="Di Bruno")
    Page.objects.create(space=other, title="NAS bruno", slug="nas", body="NAS segreto")
    html = anna.get("/docs/", {"q": "nas"}).content.decode()
    assert "Backup" in html and "NAS bruno" not in html


# ------------------------------------------------------------------------- safe Markdown

def test_markdown_is_cleaned():
    html = to_html(
        '<script>alert(1)</script><img src=x onerror="alert(2)"> [x](javascript:alert(3))'
        ' <a href="/y" style="color:red" onclick="z()">y</a> <iframe src="https://evil"></iframe>',
        Context(),
    )
    for bad in ("<script", "onerror", "javascript:", "onclick", "style=", "<iframe"):
        assert bad not in html


def test_pages_send_a_strict_content_security_policy(users, login, space):
    anna = login(users["anna"])
    new_page(anna, space)
    policy = anna.get(f"/docs/{space.public_id}/pages/restore/")["Content-Security-Policy"]
    assert "script-src 'self'" in policy and "object-src 'none'" in policy


def test_links_inside_code_are_not_references():
    text = "[[board:abc123]] e `[[board:def456]]`\n\n```\n[[board:ghi789#n1]]\n```\n[[board:abc123#n2|testo]]"
    assert references(text) == {("abc123", ""), ("abc123", "n2")}


# ------------------------------------------------------------------------- links

def test_wiki_links_between_pages(users, login, space):
    anna = login(users["anna"])
    new_page(anna, space, "Rete sede")
    new_page(anna, space, "Indice", "Vedi [[Rete sede]], [[rete-sede|la rete]] e [[Manca]]")
    html = anna.get(f"/docs/{space.public_id}/pages/indice/").content.decode()
    assert f'href="/docs/{space.public_id}/pages/rete-sede/">Rete sede</a>' in html
    assert ">la rete</a>" in html
    assert 'class="wiki-link missing"' in html and f"/docs/{space.public_id}/new/?title=Manca" in html


def test_board_links_respect_board_access(users, login, client, space):
    board = network_board(users["anna"])
    anna = login(users["anna"])
    new_page(anna, space, "Firewall", f"[[board:{board.public_id}#fw1]] [[board:{board.public_id}#gone]] [[board:nonexist]]")
    page = Page.objects.get()
    assert set(PageLink.objects.filter(page=page).values_list("board_id", "node_id")) == {(board.public_id, "fw1"), (board.public_id, "gone"), ("nonexist", "")}
    html = anna.get(f"/docs/{space.public_id}/pages/firewall/").content.decode()
    assert f'href="/b/{board.public_id}/#node=fw1"' in html and "Rete · FW principale" in html
    assert "Il nodo non esiste più" in html
    # someone who can read the page but not the board does not learn its name
    SpaceMember.objects.create(space=space, user=users["bruno"], role="viewer")
    client = as_user(users["bruno"])
    html = client.get(f"/docs/{space.public_id}/pages/firewall/").content.decode()
    assert "FW principale" not in html and "Rete ·" not in html
    # editing drops links that are gone from the text
    edit(anna, page, body=f"solo [[board:{board.public_id}]]")
    assert list(PageLink.objects.values_list("board_id", "node_id")) == [(board.public_id, "")]


def test_board_pages_api(users, login, client, space):
    board = network_board(users["anna"])
    anna = login(users["anna"])
    new_page(anna, space, "FW", f"[[board:{board.public_id}#fw1]]")
    hidden = Space.objects.create(owner=users["carla"], name="Privato")
    Page.objects.create(space=hidden, title="Nascosta", slug="nascosta")
    PageLink.objects.create(page=Page.objects.get(slug="nascosta"), board_id=board.public_id, node_id="fw1")
    answer = anna.get(f"/docs/api/boards/{board.public_id}/pages/").json()
    assert [p["title"] for p in answer["pages"]] == ["FW"] and answer["pages"][0]["node"] == "fw1"
    client = as_user(users["bruno"])  # no access to the board
    assert client.get(f"/docs/api/boards/{board.public_id}/pages/").status_code == 404


def test_link_suggestions_list_only_accessible_boards_and_their_nodes(users, login, client):
    mine = network_board(users["anna"], "Rete sede", nodes=[
        {"id": "sw1", "type": "switch", "name": "Switch piano 1", "fields": {"ip": "10.0.0.2"}},
        {"id": "fw1", "type": "firewall", "name": "FW principale"},
        {"id": "bad id!", "type": "server", "name": "Id non valido"},
    ])
    network_board(users["carla"], "Rete di Carla")
    anna = login(users["anna"])
    boards = anna.get("/docs/api/link-boards/").json()["boards"]
    assert [b["id"] for b in boards] == [mine.public_id] and boards[0]["name"] == "Rete sede"
    answer = anna.get(f"/docs/api/link-boards/{mine.public_id}/nodes/").json()
    assert [(n["id"], n["name"], n["type"], n["ip"]) for n in answer["nodes"]] == [
        ("fw1", "FW principale", "Firewall", ""), ("sw1", "Switch piano 1", "Switch", "10.0.0.2"),
    ]
    assert as_user(users["bruno"]).get(f"/docs/api/link-boards/{mine.public_id}/nodes/").status_code == 404
    client.logout()
    assert client.get("/docs/api/link-boards/").status_code == 302


def test_editor_has_the_suggestion_addresses(users, login, space):
    anna = login(users["anna"])
    html = anna.get(f"/docs/{space.public_id}/new/").content.decode()
    assert 'data-boards-url="/docs/api/link-boards/"' in html and 'data-nodes-url="/docs/api/link-boards/BOARD/nodes/"' in html


def test_new_page_from_a_board_node(users, login, space):
    board = network_board(users["anna"])
    anna = login(users["anna"])
    response = anna.get("/docs/new-page/", {"board": board.public_id, "node": "fw1"})
    assert response["Location"] == f"/docs/{space.public_id}/new/?board={board.public_id}&node=fw1"
    html = anna.get(response["Location"]).content.decode()
    assert 'value="FW principale"' in html and f"[[board:{board.public_id}#fw1]]" in html
    Space.objects.create(owner=users["anna"], name="Seconda")
    assert "Seconda" in anna.get("/docs/new-page/", {"board": board.public_id, "node": "fw1"}).content.decode()


def test_editor_config_has_the_docs_address(users, login):
    board = network_board(users["anna"])
    html = login(users["anna"]).get(f"/b/{board.public_id}/").content.decode()
    assert f"/docs/api/boards/{board.public_id}/pages/" in html


# ------------------------------------------------------------------------- attachments

def upload(client, page, name, data, fetch=False):
    from django.core.files.uploadedfile import SimpleUploadedFile

    headers = {"HTTP_X_REQUESTED_WITH": "fetch"} if fetch else {}
    return client.post(f"/docs/{page.space.public_id}/pages/{page.slug}/files/", {"file": SimpleUploadedFile(name, data)}, **headers)


def test_upload_image_and_show_it_in_the_page(users, login, space):
    anna = login(users["anna"])
    new_page(anna, space, "Schermate", "![rete](file:schema%20rete.png)")
    page = Page.objects.get()
    answer = upload(anna, page, "schema rete.png", PNG, fetch=True).json()
    file = Attachment.objects.get()
    assert file.content_type == "image/png" and file.size == len(PNG)
    assert answer["files"][0]["markdown"] == "![schema rete.png](file:schema%20rete.png)"
    html = anna.get(f"/docs/{space.public_id}/pages/{page.slug}/").content.decode()
    assert f'src="/docs/{space.public_id}/pages/{page.slug}/files/{file.pk}/"' in html
    served = anna.get(f"/docs/{space.public_id}/pages/{page.slug}/files/{file.pk}/")
    assert served["Content-Type"] == "image/png" and served["Content-Disposition"].startswith("inline")
    assert b"".join(served) == PNG
    # same name again: numbered, not overwritten
    upload(anna, page, "schema rete.png", PNG)
    assert sorted(Attachment.objects.values_list("name", flat=True)) == ["schema rete (2).png", "schema rete.png"]


def test_pdf_inline_other_files_downloaded(users, login, space):
    anna = login(users["anna"])
    new_page(anna, space)
    page = Page.objects.get()
    upload(anna, page, "manuale.pdf", b"%PDF-1.7 ...")
    upload(anna, page, "evil.svg", b"<svg onload=alert(1)>")
    upload(anna, page, "fake.png", b"<html><script>alert(1)</script>")
    upload(anna, page, "../../etc/passwd", b"x")
    files = {a.name: a for a in Attachment.objects.all()}
    assert set(files) == {"manuale.pdf", "evil.svg", "fake.png", "passwd"}
    base = f"/docs/{space.public_id}/pages/{page.slug}/files/"
    assert anna.get(f"{base}{files['manuale.pdf'].pk}/")["Content-Type"] == "application/pdf"
    for name in ("evil.svg", "fake.png"):
        served = anna.get(f"{base}{files[name].pk}/")
        assert served["Content-Type"] == "application/octet-stream" and served["Content-Disposition"].startswith("attachment")


def test_attachment_limits_and_permissions(users, login, client, settings, space):
    settings.WIKI_MAX_ATTACHMENT_BYTES = 10
    anna = login(users["anna"])
    new_page(anna, space)
    page = Page.objects.get()
    answer = upload(anna, page, "big.bin", b"x" * 11, fetch=True)
    assert answer.status_code == 400 and not Attachment.objects.exists()
    upload(anna, page, "ok.txt", b"ok")
    file = Attachment.objects.get()
    SpaceMember.objects.create(space=space, user=users["bruno"], role="viewer")
    client = as_user(users["bruno"])
    base = f"/docs/{space.public_id}/pages/{page.slug}/files/"
    assert client.get(f"{base}{file.pk}/").status_code == 200
    assert upload(client, page, "x.txt", b"x").status_code == 404
    assert client.post(f"{base}{file.pk}/delete/").status_code == 404
    client = as_user(users["carla"])
    assert client.get(f"{base}{file.pk}/").status_code == 404
    anna.post(f"{base}{file.pk}/delete/")
    assert not Attachment.objects.exists()


# ------------------------------------------------------------------------- language

def test_documentation_in_english(users, login, space):
    from boards.models import UserProfile

    UserProfile.objects.update_or_create(user=users["anna"], defaults={"language": "en"})
    anna = login(users["anna"])
    new_page(anna, space)
    for url in ("/docs/", f"/docs/{space.public_id}/", f"/docs/{space.public_id}/pages/restore/",
                f"/docs/{space.public_id}/pages/restore/edit/", f"/docs/{space.public_id}/pages/restore/history/"):
        html = anna.get(url).content.decode()
        for word in ("Documentazione", "Modifica", "Cronologia", "Allegati", "Nuova pagina", "Salva"):
            assert word not in html, f"{url}: «{word}» is not translated"
        assert "Documentation" in html
