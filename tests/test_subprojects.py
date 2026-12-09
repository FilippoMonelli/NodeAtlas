import json
from datetime import timedelta

import pytest
from django.utils import timezone

from boards.models import Board, BoardLink, BoardMember, BoardVersion
from tests.conftest import board_payload

pytestmark = pytest.mark.django_db


def sub(node_id, child=None, **extra):
    node = {"id": node_id, "type": "subproject", "name": node_id, **extra}
    if child is not None:
        node["sub"] = {"board": child.public_id if hasattr(child, "public_id") else child}
    return node


def put(client, board, nodes, *, rev=None, query=""):
    board.refresh_from_db()
    body = board_payload(board.rev if rev is None else rev, name=board.name, nodes=nodes)
    return client.put(f"/api/boards/{board.public_id}/{query}", json.dumps(body), content_type="application/json")


@pytest.fixture
def trio(users):
    sede = Board.objects.create(owner=users["anna"], name="Sede")
    filiale = Board.objects.create(owner=users["anna"], name="Filiale", kind="network")
    edificio = Board.objects.create(owner=users["anna"], name="Municipio", kind="network")
    return sede, filiale, edificio


def test_saving_a_subproject_node_creates_the_link(users, login, trio):
    sede, filiale, _ = trio
    assert put(login(users["anna"]), sede, [sub("s1", filiale)]).status_code == 200
    link = BoardLink.objects.get()
    assert (link.parent, link.child, link.node_id) == (sede, filiale, "s1")


def test_removing_the_node_removes_the_link_and_frees_the_child(users, login, trio):
    sede, filiale, _ = trio
    client = login(users["anna"])
    put(client, sede, [sub("s1", filiale)])
    assert put(client, sede, [sub("s1")]).status_code == 200  # container kept, link cleared
    assert not BoardLink.objects.exists()
    put(client, sede, [sub("s1", filiale)])
    assert put(client, sede, []).status_code == 200
    assert not BoardLink.objects.exists()


def test_a_board_has_at_most_one_parent(users, login, trio):
    sede, filiale, edificio = trio
    client = login(users["anna"])
    assert put(client, sede, [sub("s1", edificio)]).status_code == 200
    response = put(client, filiale, [sub("x", edificio)])
    assert response.status_code == 422 and response.json()["detail"]["code"] == "invalid_subproject"
    assert "già un sotto-progetto" in response.json()["detail"]["message"]
    assert BoardLink.objects.get().parent == sede


def test_same_child_twice_in_one_board_is_refused(users, login, trio):
    sede, filiale, _ = trio
    response = put(login(users["anna"]), sede, [sub("a", filiale), sub("b", filiale)])
    assert response.status_code == 422 and "un solo nodo" in response.json()["detail"]["message"]
    assert not BoardLink.objects.exists()


def test_cycles_are_refused_directly_and_through_levels(users, login, trio):
    sede, filiale, edificio = trio
    client = login(users["anna"])
    assert put(client, sede, [sub("s", sede)]).status_code == 422  # itself
    put(client, sede, [sub("s", filiale)])
    put(client, filiale, [sub("s", edificio)])
    assert BoardLink.objects.count() == 2
    response = put(client, edificio, [sub("s", sede)])  # sede > filiale > edificio > sede
    assert response.status_code == 422 and "ciclo" in response.json()["detail"]["message"]
    assert put(client, filiale, [sub("s", sede)]).status_code == 422
    assert BoardLink.objects.count() == 2


def test_cannot_link_a_board_you_cannot_access(users, login, trio):
    sede, _, _ = trio
    secret = Board.objects.create(owner=users["carla"], name="Segreta")
    response = put(login(users["anna"]), sede, [sub("s", secret)])
    assert response.status_code == 422 and not BoardLink.objects.exists()
    BoardMember.objects.create(board=secret, user=users["anna"], role="viewer")
    assert put(login(users["anna"]), sede, [sub("s", secret)]).status_code == 200


def test_existing_link_survives_losing_access_to_the_child(users, login, trio):
    sede, filiale, _ = trio
    BoardMember.objects.create(board=sede, user=users["bruno"], role="editor")
    put(login(users["anna"]), sede, [sub("s", filiale)])
    # bruno edits the parent without access to the child: the link is left as it is
    assert put(login(users["bruno"]), sede, [sub("s", filiale, name="rinominato")]).status_code == 200
    assert BoardLink.objects.get().child == filiale
    # but he cannot attach it to a new node
    assert put(login(users["bruno"]), sede, [sub("s2", filiale)]).status_code == 422


def test_reference_to_a_missing_board_is_kept_as_broken(users, login, trio):
    sede, _, _ = trio
    assert put(login(users["anna"]), sede, [sub("s", "inesistente")]).status_code == 200
    assert not BoardLink.objects.exists()
    status = login(users["anna"]).get(f"/api/boards/{sede.public_id}/subprojects/").json()["subprojects"]
    assert status == {"inesistente": {"status": "missing"}}


def test_status_ok_denied_missing(users, login, trio):
    sede, filiale, edificio = trio
    BoardMember.objects.create(board=sede, user=users["bruno"], role="viewer")
    BoardMember.objects.create(board=filiale, user=users["bruno"], role="viewer")
    put(login(users["anna"]), filiale, [{"id": "n", "type": "client"}])
    put(login(users["anna"]), sede, [sub("a", filiale), sub("b", edificio), sub("c", "sparita")])
    anna = login(users["anna"]).get(f"/api/boards/{sede.public_id}/subprojects/").json()["subprojects"]
    assert anna[filiale.public_id] == {
        "status": "ok", "name": "Filiale", "kind": "network", "nodes": 1, "edges": 0, "can_edit": True, "ports": {},
    }
    bruno = login(users["bruno"]).get(f"/api/boards/{sede.public_id}/subprojects/").json()["subprojects"]
    assert bruno[filiale.public_id]["status"] == "ok"
    assert bruno[edificio.public_id] == {"status": "denied"}  # no name leaked
    assert bruno["sparita"] == {"status": "missing"}
    assert login(users["carla"]).get(f"/api/boards/{sede.public_id}/subprojects/").status_code == 404


def test_candidates_exclude_self_ancestors_taken_and_inaccessible(users, login, trio):
    sede, filiale, edificio = trio
    other = Board.objects.create(owner=users["anna"], name="Libera")
    Board.objects.create(owner=users["carla"], name="Di carla")
    client = login(users["anna"])
    put(client, sede, [sub("s", filiale)])
    names = lambda board: sorted(b["name"] for b in client.get(f"/api/boards/{board.public_id}/subproject-candidates/").json()["boards"])
    assert names(sede) == ["Libera", "Municipio"]  # filiale is already taken
    assert names(filiale) == ["Libera", "Municipio"]  # sede is its ancestor: it would be a cycle
    assert other.name in names(edificio)
    BoardMember.objects.create(board=sede, user=users["bruno"], role="viewer")
    assert login(users["bruno"]).get(f"/api/boards/{sede.public_id}/subproject-candidates/").status_code == 403


def test_breadcrumb_from_root_to_parent_hides_restricted_levels(users, login, trio):
    sede, filiale, edificio = trio
    anna = login(users["anna"])
    put(anna, sede, [sub("u", filiale)])
    put(anna, filiale, [sub("c", edificio)])
    crumbs = anna.get(f"/api/boards/{edificio.public_id}/").json()["ancestors"]
    assert crumbs == [
        {"id": sede.public_id, "name": "Sede", "node": "u", "can_edit": True},
        {"id": filiale.public_id, "name": "Filiale", "node": "c", "can_edit": True},
    ]
    assert anna.get(f"/api/boards/{sede.public_id}/").json()["ancestors"] == []
    BoardMember.objects.create(board=edificio, user=users["bruno"], role="viewer")
    BoardMember.objects.create(board=filiale, user=users["bruno"], role="viewer")
    seen = login(users["bruno"]).get(f"/api/boards/{edificio.public_id}/").json()["ancestors"]
    assert seen[0] == {"id": None, "name": None, "node": None, "can_edit": False} and seen[1]["name"] == "Filiale"


def test_deleting_a_referenced_board_needs_explicit_confirmation(users, login, trio):
    sede, filiale, _ = trio
    anna = login(users["anna"])
    put(anna, sede, [sub("s", filiale)])
    assert anna.post(f"/b/{filiale.public_id}/elimina/").status_code == 302
    assert Board.objects.filter(pk=filiale.pk).exists()
    assert anna.post(f"/b/{filiale.public_id}/elimina/", {"confirm_structure": "1"}).status_code == 302
    assert not Board.objects.filter(pk=filiale.pk).exists()
    # the container stays in the parent, now broken
    sede.refresh_from_db()
    assert BoardLink.references(sede.data) == [("s", filiale.public_id)]
    status = anna.get(f"/api/boards/{sede.public_id}/subprojects/").json()["subprojects"]
    assert status[filiale.public_id] == {"status": "missing"}
    assert not BoardLink.objects.exists()


def test_deleting_a_parent_frees_the_children_after_confirmation(users, login, trio):
    sede, filiale, _ = trio
    anna = login(users["anna"])
    put(anna, sede, [sub("s", filiale)])
    anna.post(f"/b/{sede.public_id}/elimina/")
    assert Board.objects.filter(pk=sede.pk).exists()
    anna.post(f"/b/{sede.public_id}/elimina/", {"confirm_structure": "1"})
    assert not Board.objects.filter(pk=sede.pk).exists()
    assert Board.objects.filter(pk=filiale.pk).exists() and not BoardLink.objects.exists()
    assert put(anna, Board.objects.create(owner=users["anna"], name="Nuova"), [sub("s", filiale)]).status_code == 200


def test_plain_boards_delete_without_confirmation(users, login, trio):
    _, _, edificio = trio
    assert login(users["anna"]).post(f"/b/{edificio.public_id}/elimina/").status_code == 302
    assert not Board.objects.filter(pk=edificio.pk).exists()


def test_html_delete_requires_the_confirmation_field(users, login, trio):
    sede, filiale, _ = trio
    anna = login(users["anna"])
    put(anna, sede, [sub("s", filiale)])
    refused = anna.post(f"/b/{filiale.public_id}/elimina/")
    assert refused.status_code == 302 and Board.objects.filter(pk=filiale.pk).exists()
    page = anna.get("/").content.decode()
    assert "è il sotto-progetto di un nodo di «Sede»" in page and 'name="confirm_structure"' in page
    assert "sotto-progetto di Sede" in page
    assert anna.post(f"/b/{filiale.public_id}/elimina/", {"confirm_structure": "1"}).status_code == 302
    assert not Board.objects.filter(pk=filiale.pk).exists()


def test_duplicate_detaches_sub_projects(users, login, trio):
    sede, filiale, _ = trio
    anna = login(users["anna"])
    put(anna, sede, [sub("s", filiale), {"id": "c", "type": "client"}])
    assert anna.post(f"/b/{sede.public_id}/duplica/").status_code == 302
    copy = Board.objects.get(name="Sede (copia)")
    nodes = {n["id"]: n for n in copy.data["nodes"]}
    assert set(nodes) == {"s", "c"} and "sub" not in nodes["s"]
    assert BoardLink.objects.get().parent == sede  # the original keeps the child


def test_restore_drops_references_that_are_no_longer_valid(users, login, trio):
    sede, filiale, edificio = trio
    anna = login(users["anna"])
    put(anna, sede, [sub("s", filiale)])
    old = BoardVersion.objects.get(board=sede)
    BoardVersion.objects.filter(pk=old.pk).update(updated_at=timezone.now() - timedelta(hours=1))
    put(anna, sede, [])
    put(anna, edificio, [sub("t", filiale)])  # filiale now belongs to edificio
    response = anna.post(f"/api/boards/{sede.public_id}/versions/{old.pk}/restore/")
    assert response.status_code == 200
    nodes = response.json()["data"]["nodes"]
    assert nodes[0]["id"] == "s" and "sub" not in nodes[0]
    assert BoardLink.objects.get().parent == edificio


def test_restore_keeps_valid_references(users, login, trio):
    sede, filiale, _ = trio
    anna = login(users["anna"])
    put(anna, sede, [sub("s", filiale)])
    old = BoardVersion.objects.get(board=sede)
    BoardVersion.objects.filter(pk=old.pk).update(updated_at=timezone.now() - timedelta(hours=1))
    put(anna, sede, [])
    assert not BoardLink.objects.exists()
    anna.post(f"/api/boards/{sede.public_id}/versions/{old.pk}/restore/")
    assert BoardLink.objects.get().child == filiale


def test_conflicting_save_does_not_touch_links(users, login, trio):
    sede, filiale, _ = trio
    anna = login(users["anna"])
    assert put(anna, sede, [sub("s", filiale)], rev=5).status_code == 409
    assert not BoardLink.objects.exists()


def test_model_constraints(users, trio):
    sede, filiale, edificio = trio
    BoardLink.objects.create(parent=sede, child=filiale, node_id="a")
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        BoardLink.objects.create(parent=edificio, child=filiale, node_id="b")  # second parent
    with pytest.raises(IntegrityError), transaction.atomic():
        BoardLink.objects.create(parent=sede, child=edificio, node_id="a")  # node reused


def test_create_a_board_and_link_it_in_one_go(users, login, trio):
    """What the panel does: create an empty board of the same kind, then save the node that points to it."""
    sede, filiale, _ = trio
    client = login(users["anna"])
    created = client.post("/api/boards/", json.dumps({"name": "Municipio nuovo", "kind": filiale.kind}), content_type="application/json")
    assert created.status_code == 201
    child = Board.objects.get(public_id=created.json()["id"])
    assert (child.kind, child.owner, child.rev) == ("network", users["anna"], 0)
    # kind is inherited: the board that holds the node has the same kind
    assert put(client, filiale, [sub("s1", child)]).status_code == 200
    assert BoardLink.objects.get().child == child
    assert client.get(f"/api/boards/{filiale.public_id}/subprojects/").json()["subprojects"][child.public_id]["status"] == "ok"


def test_a_board_created_on_the_fly_can_be_linked_at_once(users, login, trio):
    """The node's "Create a new board": POST with just the name and the inherited kind, then saving the linked node."""
    sede, filiale, _ = trio
    client = login(users["anna"])
    created = client.post("/api/boards/", json.dumps({"name": "Piano 2", "kind": "network"}), content_type="application/json")
    assert created.status_code == 201 and created.json()["kind"] == "network" and created.json()["role"] == "owner"
    child = Board.objects.get(public_id=created.json()["id"])
    assert child.owner == users["anna"] and child.rev == 0 and child.data == {}
    assert put(client, sede, [sub("s1", child)]).status_code == 200
    assert BoardLink.objects.get(child=child).parent == sede
    # the new board appears among the sub-projects with 0 nodes, and is already "taken": no longer among the candidates
    status = client.get(f"/api/boards/{sede.public_id}/subprojects/").json()["subprojects"][child.public_id]
    assert status["status"] == "ok" and status["nodes"] == 0 and status["kind"] == "network"
    candidates = [b["id"] for b in client.get(f"/api/boards/{sede.public_id}/subproject-candidates/").json()["boards"]]
    assert child.public_id not in candidates


def test_saving_does_not_query_per_sub_project(users, login):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client = login(users["anna"])

    def second_save_queries(n):
        parent = Board.objects.create(owner=users["anna"], name=f"Sede {n}")
        nodes = [sub(f"s{i}", Board.objects.create(owner=users["anna"], name=f"F{n}-{i}")) for i in range(n)]
        assert put(client, parent, nodes).status_code == 200  # the first save creates the links
        with CaptureQueriesContext(connection) as queries:
            assert put(client, parent, nodes).status_code == 200
        return len(queries.captured_queries)

    assert second_save_queries(2) == second_save_queries(8)
