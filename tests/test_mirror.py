"""Sub-project ports and copies: what the parent links to a sub-project appears inside it, and edits go both ways."""

import json

import pytest

from boards import mirror
from boards.models import Board, BoardMember, BoardVersion

pytestmark = pytest.mark.django_db


def put(client, board, data):
    board.refresh_from_db()
    body = {"data": {"name": board.name, **data}, "base_rev": board.rev}
    response = client.put(f"/api/boards/{board.public_id}/", json.dumps(body), content_type="application/json")
    assert response.status_code == 200, response.content
    board.refresh_from_db()
    return response


def subnode(child, ports=4, **extra):
    return {"id": "S", "type": "subproject", "name": "Sede", "ports": ports, "portLabels": [""] * ports,
            "sub": {"board": child.public_id}, **extra}


FIREWALL = {"id": "fw", "type": "firewall", "name": "Firewall", "ports": 4, "portLabels": ["WAN", "LAN", "", ""],
            "fields": {"ip": "10.0.0.1"}, "notes": "", "custom": [], "x": 0, "y": 0}


def link(eid, start, fp, end, tp, label=""):
    return {"id": eid, "from": start, "fp": fp, "to": end, "tp": tp, "label": label, "note": "", "vlans": []}


def managed(board):
    board.refresh_from_db()
    nodes = board.data.get("nodes") or []
    uplinks = {n["uplink"]: n for n in nodes if n.get("type") == "uplink"}
    copies = {n["mirror"]["node"]: n for n in nodes if isinstance(n.get("mirror"), dict)}
    autos = [e for e in board.data.get("edges") or [] if e.get("auto")]
    return uplinks, copies, autos


@pytest.fixture
def pair(users):
    parent = Board.objects.create(owner=users["anna"], name="Sede", kind="network")
    child = Board.objects.create(owner=users["anna"], name="Filiale", kind="network")
    return parent, child


def test_a_node_linked_to_a_port_is_copied_inside_and_linked_to_that_port(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    put(client, child, {"nodes": [{"id": "sw", "type": "switch", "name": "Core", "x": 0, "y": 0}], "edges": []})
    put(client, parent, {"nodes": [subnode(child), FIREWALL], "edges": [link("e1", "fw", 2, "S", 3, "Trunk")]})

    uplinks, copies, autos = managed(child)
    assert list(uplinks) == [3] and uplinks[3]["name"] == ""
    copy = copies["fw"]
    assert (copy["type"], copy["name"], copy["fields"], copy["portLabels"]) == ("firewall", "Firewall", {"ip": "10.0.0.1"}, ["WAN", "LAN", "", ""])
    assert copy["id"] != "fw"
    # same direction as in the parent, on the same port of the copy
    assert [(e["from"], e["fp"], e["to"], e["tp"], e["label"]) for e in autos] == [(copy["id"], 2, uplinks[3]["id"], None, "Trunk")]
    # placed on the left of what the child already has, without overlapping
    assert copy["x"] < uplinks[3]["x"] < 0
    assert any(n["id"] == "sw" for n in child.data["nodes"])


def test_ticked_ports_appear_with_the_port_name(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    node = subnode(child, exposed=[1, 2, 99, "x"])
    node["portLabels"] = ["Uplink A", "", "", ""]
    put(client, parent, {"nodes": [node], "edges": []})
    uplinks, copies, _ = managed(child)
    assert sorted(uplinks) == [1, 2] and uplinks[1]["name"] == "Uplink A" and not copies

    node["exposed"] = [2]
    put(client, parent, {"nodes": [node], "edges": []})
    assert sorted(managed(child)[0]) == [2]


def test_edits_go_both_ways(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    put(client, parent, {"nodes": [subnode(child), FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]})

    # parent → child
    renamed = {**FIREWALL, "name": "Firewall nuovo", "notes": "rack 2"}
    put(client, parent, {"nodes": [subnode(child), renamed], "edges": [link("e1", "fw", 1, "S", 1)]})
    uplinks, copies, _ = managed(child)
    assert (copies["fw"]["name"], copies["fw"]["notes"]) == ("Firewall nuovo", "rack 2")

    # child → parent: the copy and the port name
    data = child.data  # (refreshed by managed())
    for n in data["nodes"]:
        if n.get("mirror"):
            n["fields"] = {"ip": "10.9.9.9"}
            n["x"] = 5000  # the position stays per board
        if n.get("type") == "uplink":
            n["name"] = "Verso la sede"
    put(client, child, data)
    parent.refresh_from_db()
    fw = next(n for n in parent.data["nodes"] if n["id"] == "fw")
    sub = next(n for n in parent.data["nodes"] if n["id"] == "S")
    assert fw["fields"] == {"ip": "10.9.9.9"} and fw["x"] == 0
    assert sub["portLabels"][0] == "Verso la sede"


def test_removing_the_link_removes_the_copy_and_its_links_inside(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    put(client, parent, {"nodes": [subnode(child), FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]})
    copy_id = managed(child)[1]["fw"]["id"]
    data = child.data
    data["nodes"].append({"id": "pc", "type": "client", "name": "PC"})
    data["edges"].append(link("own", copy_id, 3, "pc", None))
    put(client, child, data)

    put(client, parent, {"nodes": [subnode(child), FIREWALL], "edges": []})
    uplinks, copies, autos = managed(child)
    assert not uplinks and not copies and not autos
    assert [e["id"] for e in child.data["edges"]] == []
    assert [n["id"] for n in child.data["nodes"]] == ["pc"]


def test_unlinking_the_sub_project_cleans_the_child(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    put(client, parent, {"nodes": [subnode(child), FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]})
    assert managed(child)[1]
    put(client, parent, {"nodes": [{**subnode(child), "sub": None}, FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]})
    assert managed(child) == ({}, {}, [])


def test_saving_again_changes_nothing_inside(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    data = {"nodes": [subnode(child), FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]}
    put(client, parent, data)
    rev = Board.objects.get(pk=child.pk).rev
    put(client, parent, data)
    assert Board.objects.get(pk=child.pk).rev == rev
    # opening the child does not save it again either
    client.get(f"/api/boards/{child.public_id}/")
    assert Board.objects.get(pk=child.pk).rev == rev


def test_updates_from_the_other_board_merge_into_one_version(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    for name in ("A", "B", "C"):
        put(client, parent, {"nodes": [subnode(child), {**FIREWALL, "name": name}], "edges": [link("e1", "fw", 1, "S", 1)]})
    labels = list(BoardVersion.objects.filter(board=child).values_list("label", flat=True))
    assert labels == ["Aggiornato da «Sede»"]


def test_without_edit_rights_on_the_child_it_is_updated_when_an_editor_opens_it(users, login, pair):
    parent, child = pair
    BoardMember.objects.create(board=parent, user=users["bruno"], role="editor")
    BoardMember.objects.create(board=child, user=users["bruno"], role="viewer")
    anna = login(users["anna"])
    put(anna, parent, {"nodes": [subnode(child), FIREWALL], "edges": []})

    bruno = login(users["bruno"])
    put(bruno, parent, {"nodes": [subnode(child), FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]})
    rev = Board.objects.get(pk=child.pk).rev
    assert not managed(child)[1]  # bruno cannot change it
    shown = bruno.get(f"/api/boards/{child.public_id}/").json()
    assert any(n.get("mirror") for n in shown["data"]["nodes"])  # but sees it up to date
    assert Board.objects.get(pk=child.pk).rev == rev

    anna = login(users["anna"])
    anna.get(f"/api/boards/{child.public_id}/")
    assert managed(child)[1]["fw"]["name"] == "Firewall"


def test_the_child_cannot_change_the_parent_without_edit_rights(users, login, pair):
    parent, child = pair
    BoardMember.objects.create(board=parent, user=users["bruno"], role="viewer")
    BoardMember.objects.create(board=child, user=users["bruno"], role="editor")
    put(login(users["anna"]), parent, {"nodes": [subnode(child), FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]})
    data = Board.objects.get(pk=child.pk).data
    for n in data["nodes"]:
        if n.get("mirror"):
            n["name"] = "Hack"
    put(login(users["bruno"]), child, data)
    parent.refresh_from_db()
    assert next(n for n in parent.data["nodes"] if n["id"] == "fw")["name"] == "Firewall"


def test_status_shows_what_is_linked_to_each_port_inside(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    put(client, parent, {"nodes": [subnode(child, exposed=[2]), FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]})
    uplinks, copies, _ = managed(child)
    data = child.data
    data["nodes"].append({"id": "sw", "type": "switch", "name": "Core", "ports": 24})
    data["edges"].append(link("in1", "sw", 5, uplinks[2]["id"], None))
    put(client, child, data)
    status = client.get(f"/api/boards/{parent.public_id}/subprojects/").json()["subprojects"][child.public_id]
    assert status["can_edit"] is True
    assert status["ports"] == {"2": [{"name": "Core", "type": "switch", "port": 5}]}  # the copy's link is not "inside"


def test_changes_travel_through_several_levels(users, login):
    top = Board.objects.create(owner=users["anna"], name="Ente", kind="network")
    middle = Board.objects.create(owner=users["anna"], name="Sede", kind="network")
    bottom = Board.objects.create(owner=users["anna"], name="Piano", kind="network")
    client = login(users["anna"])
    put(client, top, {"nodes": [{**subnode(middle), "id": "S1"}, FIREWALL], "edges": [link("e1", "fw", 1, "S1", 1)]})
    copy_id = managed(middle)[1]["fw"]["id"]
    data = middle.data
    data["nodes"].append({**subnode(bottom), "id": "S2"})
    data["edges"].append(link("e2", copy_id, 2, "S2", 1))
    put(client, middle, data)
    assert managed(bottom)[1][copy_id]["name"] == "Firewall"

    put(client, top, {"nodes": [{**subnode(middle), "id": "S1"}, {**FIREWALL, "name": "FW centrale"}], "edges": [link("e1", "fw", 1, "S1", 1)]})
    assert managed(middle)[1]["fw"]["name"] == "FW centrale"
    assert managed(bottom)[1][copy_id]["name"] == "FW centrale"

    # and back up from the lowest level
    bottom.refresh_from_db()
    data = bottom.data
    for n in data["nodes"]:
        if n.get("mirror"):
            n["notes"] = "dal piano"
    put(client, bottom, data)
    top.refresh_from_db()
    assert next(n for n in top.data["nodes"] if n["id"] == "fw")["notes"] == "dal piano"


def test_to_child_is_stable_and_tolerates_junk():
    parent = {"nodes": [{"id": "S", "type": "subproject", "ports": 2, "exposed": [1]}, "junk", {"id": 3}],
              "edges": [{"from": "S", "to": "S"}, None, {"from": "x", "to": "S", "tp": 1}]}
    child = mirror.to_child(parent, "S", {"nodes": [], "edges": []})
    assert [n["uplink"] for n in child["nodes"]] == [1]
    assert mirror.to_child(parent, "S", child) is None
    assert mirror.to_child(parent, "missing", child) == {"nodes": [], "edges": []}  # node gone: cleaned up


def test_restoring_an_old_version_of_the_child_keeps_the_parent_as_it_is(users, login, pair):
    parent, child = pair
    client = login(users["anna"])
    put(client, parent, {"nodes": [subnode(child), FIREWALL], "edges": [link("e1", "fw", 1, "S", 1)]})
    old = BoardVersion.objects.filter(board=child).first()
    put(client, parent, {"nodes": [subnode(child), {**FIREWALL, "name": "Nuovo nome"}], "edges": [link("e1", "fw", 1, "S", 1)]})
    # several minutes later, someone restores the child's first version (where the copy had the old name)
    BoardVersion.objects.filter(board=child).update(label="")
    assert client.post(f"/api/boards/{child.public_id}/versions/{old.pk}/restore/").status_code == 200
    parent.refresh_from_db()
    assert next(n for n in parent.data["nodes"] if n["id"] == "fw")["name"] == "Nuovo nome"
    assert managed(child)[1]["fw"]["name"] == "Nuovo nome"


def test_a_new_empty_sub_project_is_not_saved_for_nothing(users, login, pair):
    parent, child = pair
    rev = child.rev
    put(login(users["anna"]), parent, {"nodes": [subnode(child)], "edges": []})
    assert Board.objects.get(pk=child.pk).rev == rev
