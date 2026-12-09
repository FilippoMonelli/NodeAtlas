import json

import pytest
from django.test import Client

from boards.models import Board, BoardMember
from tests.conftest import board_payload


def put(client, board, payload, query=""):
    return client.put(f"/api/boards/{board.public_id}/{query}", json.dumps(payload), content_type="application/json")


@pytest.fixture
def board(users):
    return Board.objects.create(owner=users["anna"], name="Anna")


@pytest.mark.django_db
def test_health_is_public(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_api_requires_login(client, board):
    assert client.get("/api/boards/").status_code == 401
    assert client.get(f"/api/boards/{board.public_id}/").status_code == 401


def test_create_and_list(users, login):
    client = login(users["anna"])
    created = client.post("/api/boards/", json.dumps({"name": "Sede"}), content_type="application/json")
    assert created.status_code == 201
    assert created.json()["role"] == "owner" and created.json()["rev"] == 0
    listing = client.get("/api/boards/").json()["boards"]
    assert [b["name"] for b in listing] == ["Sede"]


def test_names_are_trimmed_and_never_empty(users, login):
    client = login(users["anna"])
    created = client.post("/api/boards/", json.dumps({"name": "   ", "kind": "network"}), content_type="application/json").json()
    assert created["name"] == "Nuova lavagna"
    long = client.post("/api/boards/", json.dumps({"name": "  " + "x" * 300}), content_type="application/json").json()
    assert long["name"] == "x" * 200
    page = client.post("/", {"name": "  Sede  ", "kind": "backup"})
    assert page.status_code == 302 and Board.objects.filter(name="Sede").exists()


def test_one_size_limit_for_saving_and_importing():
    from django.conf import settings
    assert settings.MAX_BOARD_BYTES == 10 * 1024 * 1024
    assert settings.DATA_UPLOAD_MAX_MEMORY_SIZE > settings.MAX_BOARD_BYTES


def test_stranger_gets_404_not_403(users, login, board):
    client = login(users["bruno"])
    assert client.get(f"/api/boards/{board.public_id}/").status_code == 404
    assert put(client, board, board_payload()).status_code == 404
    assert client.post(f"/b/{board.public_id}/elimina/").status_code == 404
    assert client.get("/api/boards/").json()["boards"] == []


def test_save_increments_revision_and_renames(users, login, board):
    client = login(users["anna"])
    first = put(client, board, board_payload(0))
    assert first.status_code == 200 and first.json()["rev"] == 1
    second = put(client, board, board_payload(1, name="Nuovo nome"))
    assert second.json()["rev"] == 2 and second.json()["name"] == "Nuovo nome"
    loaded = client.get(f"/api/boards/{board.public_id}/").json()
    assert loaded["data"]["nodes"][0]["id"] == "n1" and loaded["name"] == "Nuovo nome"


def test_stale_revision_conflicts_and_force_overrides(users, login, board):
    client = login(users["anna"])
    put(client, board, board_payload(0))
    stale = put(client, board, board_payload(0, name="Vecchia"))
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "revision_conflict" and stale.json()["detail"]["rev"] == 1
    forced = put(client, board, board_payload(0, name="Forzata"), "?force=true")
    assert forced.status_code == 200 and forced.json()["rev"] == 2


def test_unknown_fields_are_preserved(users, login, board):
    client = login(users["anna"])
    put(client, board, board_payload(0, futuro={"a": 1}))
    assert client.get(f"/api/boards/{board.public_id}/").json()["data"]["futuro"] == {"a": 1}


@pytest.mark.parametrize("payload", [
    {"data": [], "base_rev": 0},
    {"data": {"nodes": "x"}, "base_rev": 0},
    {"data": {}, "base_rev": -1},
    {"data": {}, "base_rev": "0"},
    {"data": {}},
])
def test_invalid_bodies(users, login, board, payload):
    assert put(login(users["anna"]), board, payload).status_code == 422


def test_too_many_nodes_and_too_large(users, login, board, settings):
    client = login(users["anna"])
    assert put(client, board, board_payload(0, nodes=[{}] * 2001)).status_code == 422
    settings.MAX_BOARD_BYTES = 1000
    assert put(client, board, board_payload(0, notes="x" * 2000)).status_code == 413


def test_invalid_json(users, login, board):
    response = login(users["anna"]).put(f"/api/boards/{board.public_id}/", "{no", content_type="application/json")
    assert response.status_code == 400


def test_viewer_reads_but_cannot_write(users, login, board):
    BoardMember.objects.create(board=board, user=users["bruno"], role="viewer")
    client = login(users["bruno"])
    got = client.get(f"/api/boards/{board.public_id}/").json()
    assert got["role"] == "viewer" and got["can_edit"] is False
    assert put(client, board, board_payload(0)).status_code == 403
    assert client.post(f"/b/{board.public_id}/elimina/").status_code == 404


def test_editor_writes_but_cannot_delete(users, login, board):
    BoardMember.objects.create(board=board, user=users["bruno"], role="editor")
    client = login(users["bruno"])
    assert put(client, board, board_payload(0)).status_code == 200
    assert client.post(f"/b/{board.public_id}/elimina/").status_code == 404


def test_delete_and_duplicate_are_pages_not_api(users, login, board):
    # The editor and the list use the HTML forms: the JSON API has no delete or duplicate.
    client = login(users["anna"])
    assert client.delete(f"/api/boards/{board.public_id}/").status_code == 405
    assert client.post(f"/api/boards/{board.public_id}/duplicate/").status_code == 404
    assert Board.objects.count() == 1


def test_csrf_is_enforced_for_writes(users, board):
    client = Client(enforce_csrf_checks=True)
    client.force_login(users["anna"])
    response = client.put(f"/api/boards/{board.public_id}/", json.dumps(board_payload()), content_type="application/json")
    assert response.status_code == 403


def test_board_kind_defaults_to_backup_and_can_be_network(users, login):
    client = login(users["anna"])
    default = client.post("/api/boards/", json.dumps({"name": "A"}), content_type="application/json")
    assert default.json()["kind"] == "backup"
    network = client.post("/api/boards/", json.dumps({"name": "Rete", "kind": "network"}), content_type="application/json")
    assert network.status_code == 201 and network.json()["kind"] == "network"
    listing = {b["name"]: b["kind"] for b in client.get("/api/boards/").json()["boards"]}
    assert listing == {"A": "backup", "Rete": "network"}
    bad = client.post("/api/boards/", json.dumps({"kind": "boh"}), content_type="application/json")
    assert bad.status_code == 422


def test_kind_cannot_be_changed_by_saving(users, login):
    client = login(users["anna"])
    created = client.post("/api/boards/", json.dumps({"name": "Rete", "kind": "network"}), content_type="application/json").json()
    board = Board.objects.get(public_id=created["id"])
    put(client, board, board_payload(0, kind="backup"))
    assert client.get(f"/api/boards/{board.public_id}/").json()["kind"] == "network"
