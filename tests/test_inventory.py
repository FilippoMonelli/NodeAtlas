"""Inventory: the drawing <-> inventory sync, the API and its permissions."""

import json

import pytest

from boards.models import Board, BoardMember, BoardVersion
from inventory.models import Asset, DiscoveredItem, InventoryEvent, Relation
from inventory.sync import assets_from_board, kind_for, relations_from_board


def patch(client, url, payload):
    return client.patch(url, json.dumps(payload), content_type="application/json")


def post(client, url, payload):
    return client.post(url, json.dumps(payload), content_type="application/json")


NODES = [
    {"id": "fw", "type": "firewall", "name": "FW", "x": 10, "y": 20, "fields": {"ip": "192.168.1.1", "where": "CED"},
     "monitor": {"method": "ping"}},
    {"id": "sw", "type": "switch", "name": "SW", "x": 200, "y": 20, "fields": {"ip": "192.168.1.2"}},
    {"id": "srv", "type": "server", "name": "SRV1", "x": 300, "y": 20, "fields": {"ip": "192.168.1.10", "model": "Dell R650"}},
    {"id": "pc", "type": "client", "name": "PC", "x": 400, "y": 20, "fields": {"ip": "192.168.1.50", "mac": "aa-bb-cc-dd-ee-ff"}},
    {"id": "pp", "type": "patchpanel", "name": "PP", "fields": {"where": "Armadio"}},
    {"id": "sp", "type": "subproject", "name": "Sede"},
    {"id": "copy", "type": "client", "name": "Copia", "mirror": {"node": "x"}},
    {"id": "up1", "type": "uplink", "uplink": 1},
]
EDGES = [
    {"id": "e1", "from": "fw", "to": "sw"}, {"id": "e2", "from": "sw", "to": "srv", "label": "10G"},
    {"id": "e3", "from": "sw", "to": "sp"}, {"id": "e4", "from": "pp", "to": "pp", "fp": 1, "tp": 2},
]


@pytest.fixture
def board(users):
    data = {"kind": "network", "name": "Rete", "nodes": [dict(n) for n in NODES], "edges": [dict(e) for e in EDGES]}
    return Board.objects.create(owner=users["anna"], name="Rete", kind="network", data=data)


def save(board, user, mutate, **kwargs):
    data = json.loads(json.dumps(board.data))
    mutate(data)
    board.save_content(data, board.rev, author=user, **kwargs)
    board.refresh_from_db()


def asset(node_id):
    return Asset.objects.get(node_id=node_id)


# ---- reading the drawing ---------------------------------------------------------------------------

def test_only_real_devices_become_assets():
    found = {a["node_id"]: a for a in assets_from_board({"nodes": NODES, "edges": EDGES})}
    assert set(found) == {"fw", "sw", "srv", "pc", "pp"}  # no sub-project, copies or uplinks
    assert found["fw"]["ip_addresses"] == ["192.168.1.1"] and found["fw"]["site"] == "CED"
    assert found["pc"]["mac"] == "AA:BB:CC:DD:EE:FF" and found["pc"]["kind"] == "client"
    assert "ip_addresses" not in found["pp"] and found["pp"]["site"] == "Armadio"
    assert found["srv"]["monitor"] == {} and found["fw"]["monitor"] == {"method": "ping"}


def test_links_between_devices_become_relations():
    relations = relations_from_board({"nodes": NODES, "edges": EDGES})
    assert [(r["source"], r["target"], r["label"]) for r in relations] == [("fw", "sw", ""), ("sw", "srv", "10G")]


@pytest.mark.parametrize("node, kind", [
    ({"type": "server", "fields": {"model": "Dell R650"}}, "physical_server"),
    ({"type": "server", "fields": {"model": "VM su Proxmox"}}, "vm"),
    ({"type": "client", "fields": {"ctype": "Server"}}, "physical_server"),
    ({"type": "client", "fields": {"ctype": "Stampante"}}, "client"),
    ({"type": "ap"}, "access_point"), ({"type": "radiolink"}, "access_point"), ({"type": "switch"}, "switch"),
    ({"type": "internet"}, "other"), ({"type": "patchpanel"}, "other"),
])
def test_kind_of_a_drawn_node(node, kind):
    assert kind_for(node) == kind


# ---- drawing -> inventory ----------------------------------------------------------------------

@pytest.mark.django_db
def test_saving_a_network_board_fills_the_inventory(board):
    assert Asset.objects.filter(board=board).count() == 5
    fw = asset("fw")
    assert (fw.name, fw.kind, fw.ip, fw.site, fw.pos_x, fw.pos_y, fw.origin) == ("FW", "firewall", "192.168.1.1", "CED", 10, 20, "drawn")
    assert fw.state == "unknown" and asset("sw").state == "unmonitored"
    assert Relation.objects.filter(board=board).count() == 2


@pytest.mark.django_db
def test_backup_boards_have_no_inventory(users):
    Board.objects.create(owner=users["anna"], name="B", kind="backup", data={"nodes": [{"id": "n1", "type": "source"}]})
    assert not Asset.objects.exists()


@pytest.mark.django_db
def test_edits_on_the_board_reach_the_inventory(board, users):
    def edit(data):
        data["nodes"][0]["name"] = "Firewall sede"
        data["nodes"][0]["fields"]["ip"] = "192.168.1.254"
        data["nodes"][0]["x"] = 99
        data["edges"] = [e for e in data["edges"] if e["id"] != "e1"]
    save(board, users["anna"], edit)
    fw = asset("fw")
    assert (fw.name, fw.ip, fw.pos_x) == ("Firewall sede", "192.168.1.254", 99)
    assert not Relation.objects.filter(edge_id="e1").exists()


@pytest.mark.django_db
def test_a_removed_node_comes_back_with_its_children_after_an_undo(board, users):
    srv = asset("srv")
    vm = Asset.objects.create(board=board, name="VM web", kind="vm", parent=srv)
    original = json.loads(json.dumps(board.data))
    save(board, users["anna"], lambda d: d.update(nodes=[n for n in d["nodes"] if n["id"] != "srv"]))
    srv.refresh_from_db()
    assert srv.removed_at is not None and Asset.objects.alive().filter(node_id="srv").count() == 0
    assert InventoryEvent.objects.filter(kind="removed", asset=srv).exists()
    save(board, users["anna"], lambda d: d.update(nodes=original["nodes"]))
    srv.refresh_from_db()
    vm.refresh_from_db()
    assert srv.removed_at is None and vm.parent_id == srv.pk


@pytest.mark.django_db
def test_kind_corrected_in_the_inventory_stays_until_the_node_type_changes(board, users):
    srv = asset("srv")
    srv.kind = "vm"
    srv.save()
    save(board, users["anna"], lambda d: d["nodes"][2].update(name="SRV-1"))
    assert asset("srv").kind == "vm"
    save(board, users["anna"], lambda d: d["nodes"][2].update(type="switch"))
    assert asset("srv").kind == "switch"


@pytest.mark.django_db
def test_a_mac_learned_by_the_scans_survives_a_save_of_a_board_without_it(board, users):
    Asset.objects.filter(node_id="srv").update(mac="00:11:22:33:44:55")  # a server node has no MAC field
    pc = asset("pc")
    save(board, users["anna"], lambda d: d["nodes"][3]["fields"].update(mac=""))
    assert asset("pc").mac == pc.mac  # the client's MAC field emptied: the inventory keeps it
    save(board, users["anna"], lambda d: d["nodes"][3]["fields"].update(mac="AA:AA:AA:AA:AA:AA"))
    assert asset("pc").mac == "AA:AA:AA:AA:AA:AA" and asset("srv").mac == "00:11:22:33:44:55"


@pytest.mark.django_db
def test_switching_the_check_on_and_off(board, users):
    save(board, users["anna"], lambda d: d["nodes"][1].update(monitor={"method": "ping"}))
    assert asset("sw").state == "unknown" and asset("sw").monitor == {"method": "ping"}
    save(board, users["anna"], lambda d: d["nodes"][1].pop("monitor"))
    assert asset("sw").state == "unmonitored"


@pytest.mark.django_db
def test_imported_nodes_are_marked_as_imported(board, users):
    save(board, users["anna"], lambda d: d["nodes"].append({"id": "new", "type": "switch", "name": "SW2"}), origin="imported")
    assert asset("new").origin == "imported" and asset("fw").origin == "drawn"


@pytest.mark.django_db
def test_editor_saves_through_the_api_sync_the_inventory(board, users, login):
    client = login(users["anna"])
    data = json.loads(json.dumps(board.data))
    data["nodes"].append({"id": "ap1", "type": "ap", "name": "AP", "fields": {"ip": "192.168.1.30"}})
    reply = client.put(f"/api/boards/{board.public_id}/", json.dumps({"data": data, "base_rev": board.rev}), content_type="application/json")
    assert reply.status_code == 200
    assert asset("ap1").kind == "access_point"


# ---- inventory -> drawing ----------------------------------------------------------------------

@pytest.mark.django_db
def test_inventory_changes_to_drawn_fields_are_written_into_the_board(board, users, login):
    client = login(users["anna"])
    fw = asset("fw")
    rev = board.rev
    reply = patch(client, f"/api/inventory/assets/{fw.pk}/", {"name": "FW nuovo", "ip_addresses": "192.168.1.253", "site": "Sala server"})
    assert reply.status_code == 200, reply.content
    board.refresh_from_db()
    node = next(n for n in board.data["nodes"] if n["id"] == "fw")
    assert node["name"] == "FW nuovo" and node["fields"]["ip"] == "192.168.1.253" and node["fields"]["where"] == "Sala server"
    assert board.rev == rev + 1 and BoardVersion.objects.filter(board=board).first().label == "Aggiornato dall'inventario"
    assert reply.json()["asset"]["ip_addresses"] == ["192.168.1.253"]


@pytest.mark.django_db
def test_inventory_only_fields_do_not_touch_the_board(board, users, login):
    client = login(users["anna"])
    rev = board.rev
    reply = patch(client, f"/api/inventory/assets/{asset('srv').pk}/",
                  {"responsible": "Mario Rossi", "tags": "produzione, critico", "show_on_screen": True, "kind": "vm"})
    assert reply.status_code == 200
    board.refresh_from_db()
    srv = asset("srv")
    assert board.rev == rev and srv.responsible == "Mario Rossi" and srv.tags == ["produzione", "critico"]
    assert srv.show_on_screen and srv.kind == "vm"
    assert InventoryEvent.objects.filter(kind="changed", asset=srv).exists()


@pytest.mark.django_db
def test_invalid_changes_are_refused(board, users, login):
    client = login(users["anna"])
    url = f"/api/inventory/assets/{asset('srv').pk}/"
    for payload in ({"ip_addresses": "boh"}, {"mac": "zz"}, {"kind": "astronave"}, {"show_on_screen": "sì"},
                    {"port": 70000}, {"tags": ["<script>"]}, {"name": 5}, {"monitor": {"method": "nmap"}}):
        assert patch(client, url, payload).status_code == 422, payload
    assert patch(client, f"/api/inventory/assets/{asset('pc').pk}/", {"kind": "service"}).status_code == 422


# ---- hosted assets ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_guests_of_a_drawn_server_are_drawn_inside_it(board, users, login):
    client = login(users["anna"])
    srv = asset("srv")
    rev = board.rev
    vm = post(client, "/api/inventory/assets/", {"board": board.public_id, "name": "VM web", "kind": "vm", "parent": srv.pk,
                                                  "ip_addresses": ["192.168.1.60"], "monitor": {"method": "ping"}, "responsible": "Anna"})
    assert vm.status_code == 201, vm.content
    vm_id = vm.json()["asset"]["id"]
    web = post(client, "/api/inventory/assets/", {"board": board.public_id, "name": "nginx", "kind": "service",
                                                   "parent": vm_id, "port": 443})
    assert web.status_code == 201 and web.json()["asset"]["protocol"] == "tcp" and web.json()["asset"]["state"] == "unknown"
    board.refresh_from_db()
    assert board.rev == rev + 2  # both drawn, embedded: VM in the server, service in the VM
    nodes = {n.get("name"): n for n in board.data["nodes"]}
    assert nodes["VM web"]["host"] == "srv" and nodes["VM web"]["type"] == "vm" and nodes["VM web"]["fields"]["ip"] == "192.168.1.60"
    assert nodes["nginx"]["host"] == nodes["VM web"]["id"] and nodes["nginx"]["fields"] == {"port": "443", "proto": "TCP"}
    created = Asset.objects.get(pk=vm_id)
    assert created.parent_id == srv.pk and created.responsible == "Anna" and created.origin == "manual"
    detail = client.get(f"/api/inventory/assets/{srv.pk}/").json()
    assert [c["name"] for c in detail["children"]] == ["VM web"]
    # a loop is refused; a guest without guests can be removed from here, a free drawn node cannot
    assert patch(client, f"/api/inventory/assets/{srv.pk}/", {"parent": web.json()["asset"]["id"]}).status_code == 422
    assert client.delete(f"/api/inventory/assets/{vm_id}/").status_code == 409  # it still hosts nginx
    assert client.delete(f"/api/inventory/assets/{web.json()['asset']['id']}/").status_code == 204
    board.refresh_from_db()
    assert "nginx" not in {n.get("name") for n in board.data["nodes"]}
    assert client.delete(f"/api/inventory/assets/{srv.pk}/").status_code == 409


@pytest.mark.django_db
def test_assets_of_hosts_that_are_not_drawn_stay_in_the_inventory(board, users, login):
    client = login(users["anna"])
    host = Asset.objects.create(board=board, name="Cloud VM", kind="vm", origin="agent")
    rev = board.rev
    svc = post(client, "/api/inventory/assets/", {"board": board.public_id, "name": "api", "kind": "service", "parent": host.pk, "port": 8080})
    assert svc.status_code == 201
    board.refresh_from_db()
    assert board.rev == rev and Asset.objects.get(pk=svc.json()["asset"]["id"]).node_id == ""
    assert client.delete(f"/api/inventory/assets/{svc.json()['asset']['id']}/").status_code == 204


@pytest.mark.django_db
def test_embedding_on_the_board_is_the_inventory_hierarchy(board, users):
    def embed(data):
        data["nodes"] += [
            {"id": "vm1", "type": "vm", "name": "VM1", "host": "srv", "fields": {"ip": "192.168.1.61"}},
            {"id": "db", "type": "service", "name": "postgres", "host": "vm1", "fields": {"port": "5432", "proto": "TCP"}},
            {"id": "virt", "type": "server", "name": "Server virtuale", "host": "srv", "fields": {"ip": "192.168.1.62"}},
            {"id": "bad", "type": "switch", "name": "SW in server", "host": "srv"},       # a switch cannot be a guest
            {"id": "ghost", "type": "vm", "name": "Orfana", "host": "missing"},
        ]
    save(board, users["anna"], embed)
    srv, vm1, db, virt = asset("srv"), asset("vm1"), asset("db"), asset("virt")
    assert (vm1.parent_id, vm1.kind) == (srv.pk, "vm")
    assert (db.parent_id, db.kind, db.port, db.protocol, db.state) == (vm1.pk, "service", 5432, "tcp", "unknown")
    assert (virt.parent_id, virt.kind) == (srv.pk, "vm")  # a server inside a server is a virtual one
    assert asset("bad").parent_id is None and asset("ghost").parent_id is None
    assert vm1.site == ""  # the server has no site in this drawing...
    save(board, users["anna"], lambda d: d["nodes"][2]["fields"].update(where="CED"))
    assert asset("vm1").site == "CED" and asset("db").site == "CED"  # ...guests take their host's
    assert asset("virt").site == "CED"  # also an embedded server whose own "where" is empty
    # taken out of the server on the board: free in the inventory too
    save(board, users["anna"], lambda d: next(n for n in d["nodes"] if n["id"] == "vm1").pop("host"))
    assert asset("vm1").parent_id is None and asset("db").parent_id == asset("vm1").pk


@pytest.mark.django_db
def test_changing_the_host_from_the_inventory_moves_the_node_on_the_board(board, users, login):
    save(board, users["anna"], lambda d: d["nodes"].append({"id": "vm1", "type": "vm", "name": "VM1"}))
    client = login(users["anna"])
    vm1, srv = asset("vm1"), asset("srv")
    assert patch(client, f"/api/inventory/assets/{vm1.pk}/", {"parent": srv.pk}).status_code == 200
    board.refresh_from_db()
    assert next(n for n in board.data["nodes"] if n["id"] == "vm1")["host"] == "srv"
    assert asset("vm1").parent_id == srv.pk
    assert patch(client, f"/api/inventory/assets/{vm1.pk}/", {"parent": asset("sw").pk}).status_code == 422  # not a host
    assert patch(client, f"/api/inventory/assets/{asset('sw').pk}/", {"parent": srv.pk}).status_code == 422  # not a guest
    assert patch(client, f"/api/inventory/assets/{vm1.pk}/", {"parent": None}).status_code == 200
    board.refresh_from_db()
    assert "host" not in next(n for n in board.data["nodes"] if n["id"] == "vm1")


@pytest.mark.django_db
def test_a_host_must_be_on_the_same_board(board, users, login):
    other = Board.objects.create(owner=users["anna"], name="Altra", kind="network",
                                 data={"nodes": [{"id": "x", "type": "server", "name": "X"}]})
    foreign = Asset.objects.get(board=other)
    reply = post(login(users["anna"]), "/api/inventory/assets/", {"board": board.public_id, "name": "VM", "parent": foreign.pk})
    assert reply.status_code == 422


# ---- permissions -------------------------------------------------------------------------------

@pytest.mark.django_db
def test_readers_read_editors_edit_strangers_see_nothing(board, users, login):
    BoardMember.objects.create(board=board, user=users["bruno"], role="viewer")
    fw = asset("fw")
    viewer = login(users["bruno"])
    assert len(viewer.get("/api/inventory/assets/").json()["assets"]) == 5
    assert viewer.get(f"/api/inventory/assets/{fw.pk}/").status_code == 200
    assert patch(viewer, f"/api/inventory/assets/{fw.pk}/", {"name": "x"}).status_code == 403
    assert post(viewer, "/api/inventory/assets/", {"board": board.public_id, "name": "VM"}).status_code == 403
    stranger = login(users["carla"])
    assert stranger.get("/api/inventory/assets/").json()["assets"] == []
    assert stranger.get(f"/api/inventory/assets/{fw.pk}/").status_code == 404
    assert stranger.get(f"/api/inventory/map/?board={board.public_id}").status_code == 404
    assert stranger.get(f"/api/inventory/summary/").json()["total"] == 0
    assert stranger.get(f"/api/inventory/assets/{fw.pk}/history/").status_code == 404


@pytest.mark.django_db
def test_api_needs_a_session(client, board):
    assert client.get("/api/inventory/assets/").status_code == 401
    assert client.get("/api/inventory/summary/").status_code == 401


# ---- reading -----------------------------------------------------------------------------------

@pytest.mark.django_db
def test_filters(board, users, login):
    client = login(users["anna"])
    patch(client, f"/api/inventory/assets/{asset('srv').pk}/", {"tags": ["produzione"]})
    names = lambda query: sorted(a["name"] for a in client.get(f"/api/inventory/assets/?{query}").json()["assets"])
    assert names("site=CED") == ["FW"]
    assert names("kind=switch&kind=firewall") == ["FW", "SW"]
    assert names("state=unknown") == ["FW"]
    assert names("q=192.168.1.5") == ["PC"]
    assert names("tag=produzione") == ["SRV1"]
    assert names(f"board={board.public_id}&node=pc") == ["PC"]


@pytest.mark.django_db
def test_summary_and_map(board, users, login):
    client = login(users["anna"])
    DiscoveredItem.objects.create(board=board, ip="192.168.1.99")
    summary = client.get("/api/inventory/summary/").json()
    assert summary["total"] == 5 and summary["counts"]["unknown"] == 1 and summary["counts"]["unmonitored"] == 4
    assert summary["pending"] == 1 and summary["sites"] == ["Armadio", "CED"]
    board_map = client.get(f"/api/inventory/map/?board={board.public_id}").json()
    assert len(board_map["assets"]) == 5 and len(board_map["relations"]) == 2 and board_map["pending"] == 1
    assert client.get("/api/inventory/boards/").json()["boards"][0]["assets"] == 5


@pytest.mark.django_db
def test_events_after_an_id(board, users, login):
    client = login(users["anna"])
    last = client.get("/api/inventory/summary/").json()["last_event"]
    patch(client, f"/api/inventory/assets/{asset('srv').pk}/", {"responsible": "Anna"})
    events = client.get(f"/api/inventory/events/?after={last}").json()["events"]
    assert [e["kind"] for e in events] == ["changed"] and events[0]["user"] == "anna"
