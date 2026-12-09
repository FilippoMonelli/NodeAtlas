import json
from datetime import timedelta

import pytest
from django.utils import timezone

from boards.models import Board, BoardMember, BoardVersion
from tests.conftest import board_payload

pytestmark = pytest.mark.django_db


def put(client, board_id, rev, **extra):
    return client.put(f"/api/boards/{board_id}/", data=json.dumps(board_payload(rev, **extra)), content_type="application/json")


def make_board(users, **kwargs):
    return Board.objects.create(owner=users["anna"], name="Rete", **kwargs)


def test_saves_by_the_same_author_are_coalesced(users, login):
    board = make_board(users)
    client = login(users["anna"])
    for rev in range(3):
        assert put(client, board.public_id, rev, name=f"v{rev}").status_code == 200
    versions = list(board.versions.all())
    assert len(versions) == 1
    assert versions[0].name == "v2" and versions[0].rev == 3 and versions[0].author == users["anna"]


def test_old_or_foreign_saves_start_a_new_version(users, login):
    board = make_board(users)
    BoardMember.objects.create(board=board, user=users["bruno"], role="editor")
    assert put(login(users["anna"]), board.public_id, 0, name="di anna").status_code == 200
    assert put(login(users["bruno"]), board.public_id, 1, name="di bruno").status_code == 200
    assert [v.author.username for v in board.versions.all()] == ["bruno", "anna"]
    # after the coalescing window the same author gets a new entry
    BoardVersion.objects.filter(board=board).update(updated_at=timezone.now() - timedelta(minutes=30))
    assert put(login(users["bruno"]), board.public_id, 2, name="di nuovo bruno").status_code == 200
    assert board.versions.count() == 3


def test_history_is_pruned(users, login, monkeypatch):
    monkeypatch.setattr(BoardVersion, "KEEP", 3)
    board = make_board(users)
    for rev in range(6):
        board.save_content({"name": f"v{rev}"}, rev, label=f"nota {rev}")
    assert board.versions.count() == 3
    assert [v.name for v in board.versions.all()] == ["v5", "v4", "v3"]


def test_list_detail_and_access_rules(users, login):
    board = make_board(users)
    BoardMember.objects.create(board=board, user=users["bruno"], role="viewer")
    put(login(users["anna"]), board.public_id, 0, name="uno")
    version = board.versions.first()

    bruno = login(users["bruno"])
    listing = bruno.get(f"/api/boards/{board.public_id}/versions/").json()["versions"]
    assert listing[0]["author"] == "anna" and listing[0]["nodes"] == 1 and "data" not in listing[0]
    detail = bruno.get(f"/api/boards/{board.public_id}/versions/{version.pk}/").json()
    assert detail["data"]["name"] == "uno"

    carla = login(users["carla"])  # no access: same answer as for a board that does not exist
    assert carla.get(f"/api/boards/{board.public_id}/versions/").status_code == 404
    assert carla.get(f"/api/boards/{board.public_id}/versions/{version.pk}/").status_code == 404


def test_restore_makes_a_new_revision_and_keeps_history(users, login):
    board = make_board(users)
    client = login(users["anna"])
    put(client, board.public_id, 0, name="prima")
    first = board.versions.first()
    BoardVersion.objects.filter(pk=first.pk).update(updated_at=timezone.now() - timedelta(minutes=30))
    put(client, board.public_id, 1, name="dopo")

    response = client.post(f"/api/boards/{board.public_id}/versions/{first.pk}/restore/")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["name"] == "prima" and body["rev"] == 3
    board.refresh_from_db()
    assert board.name == "prima"
    names = [v.name for v in board.versions.all()]
    assert names == ["prima", "dopo", "prima"]  # the "dopo" version is still there
    assert board.versions.first().label.startswith("Ripristino")


def test_restore_needs_edit_rights(users, login):
    board = make_board(users)
    BoardMember.objects.create(board=board, user=users["bruno"], role="viewer")
    put(login(users["anna"]), board.public_id, 0, name="x")
    version = board.versions.first()
    assert login(users["bruno"]).post(f"/api/boards/{board.public_id}/versions/{version.pk}/restore/").status_code == 403
    assert login(users["carla"]).post(f"/api/boards/{board.public_id}/versions/{version.pk}/restore/").status_code == 404
    other = Board.objects.create(owner=users["anna"], name="Altra")
    assert login(users["anna"]).post(f"/api/boards/{other.public_id}/versions/{version.pk}/restore/").status_code == 404


def test_duplicate(users, login):
    board = make_board(users, kind="network")
    BoardMember.objects.create(board=board, user=users["bruno"], role="viewer")
    put(login(users["anna"]), board.public_id, 0, name="Rete", nodes=[{"id": "a", "type": "client"}, {"id": "b", "type": "switch"}])

    # a viewer can copy it: the copy belongs to them, nobody else sees it
    response = login(users["bruno"]).post(f"/b/{board.public_id}/duplica/")
    copy = Board.objects.get(owner=users["bruno"])
    assert response.status_code == 302 and response["Location"] == f"/b/{copy.public_id}/"
    assert copy.kind == "network" and copy.name == "Rete (copia)"
    assert len(copy.data["nodes"]) == 2 and copy.data["name"] == "Rete (copia)"
    assert not copy.members.exists() and copy.rev == 1

    page = login(users["anna"]).post(f"/b/{board.public_id}/duplica/")
    assert page.status_code == 302 and Board.objects.filter(owner=users["anna"], name="Rete (copia)").count() == 1
    assert login(users["carla"]).post(f"/b/{board.public_id}/duplica/").status_code == 404
    assert login(users["anna"]).get(f"/b/{board.public_id}/duplica/").status_code == 405
