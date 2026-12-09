import io
import json
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from boards import archive
from boards.models import Board, BoardLink, BoardMember, BoardVersion

pytestmark = pytest.mark.django_db


def net_data(name, nodes=None):
    return {"name": name, "kind": "network", "nodes": nodes or [{"id": "n1", "type": "switch", "name": "Core"}], "edges": []}


@pytest.fixture
def boards(users):
    anna = users["anna"]
    child = Board.objects.create(owner=anna, name="Filiale Nord", kind="network")
    child.save_content(net_data("Filiale Nord"), 0, author=anna)
    parent = Board.objects.create(owner=anna, name="Sede centrale", kind="network")
    parent.save_content(net_data("Sede centrale", [
        {"id": "s1", "type": "subproject", "name": "Nord", "sub": {"board": child.public_id}},
        {"id": "n2", "type": "switch", "name": "Core", "ref": {"board": child.public_id, "node": "n1", "name": "Filiale Nord"}},
    ]), 0, author=anna)
    return parent, child


def upload(name, content):
    return SimpleUploadedFile(name, content, content_type="application/octet-stream")


def zip_of(files: dict) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buffer.getvalue()


# ---------------------------------------------------------------- export

def test_export_one_board_as_brd(users, login, boards):
    parent, _child = boards
    response = login(users["anna"]).get(f"/esporta/?id={parent.public_id}")
    assert response.status_code == 200
    assert response["Content-Disposition"] == 'attachment; filename="sede-centrale.brd"'
    doc = json.loads(response.content)
    assert doc["format"] == "nodeatlas/board" and doc["version"] == 1
    assert doc["board"]["id"] == parent.public_id and doc["board"]["kind"] == "network"
    assert doc["data"]["nodes"][0]["sub"]["board"] == boards[1].public_id


def test_export_several_boards_as_zip(users, login, boards):
    parent, child = boards
    twin = Board.objects.create(owner=users["anna"], name="Sede centrale", kind="backup")
    response = login(users["anna"]).get(f"/esporta/?id={parent.public_id}&id={child.public_id}&id={twin.public_id}")
    assert response["Content-Type"] == "application/zip"
    assert response["Content-Disposition"].startswith('attachment; filename="lavagne-')
    with zipfile.ZipFile(io.BytesIO(response.content)) as z:
        names = sorted(z.namelist())
        manifest = json.loads(z.read("manifest.json"))
    assert names == ["filiale-nord.brd", "manifest.json", "sede-centrale-2.brd", "sede-centrale.brd"]
    assert [b["id"] for b in manifest["boards"]] == [parent.public_id, child.public_id, twin.public_id]


def test_export_needs_access(users, login, boards):
    parent, _child = boards
    other = Board.objects.create(owner=users["bruno"], name="Segreta")
    client = login(users["carla"])
    assert client.get(f"/esporta/?id={parent.public_id}").status_code == 404
    # a single inaccessible board makes the whole request fail
    assert login(users["anna"]).get(f"/esporta/?id={parent.public_id}&id={other.public_id}").status_code == 404
    BoardMember.objects.create(board=parent, user=users["carla"], role="viewer")
    assert client.get(f"/esporta/?id={parent.public_id}").status_code == 200


def test_export_without_selection(users, login):
    response = login(users["anna"]).get("/esporta/", follow=True)
    assert "Seleziona almeno una lavagna" in response.content.decode()


def test_list_has_export_and_import(users, login, boards):
    html = login(users["anna"]).get("/").content.decode()
    assert 'id="exportForm"' in html and 'form="exportForm"' in html
    assert f'/esporta/?id={boards[0].public_id}' in html and 'action="/importa/"' in html
    assert 'aria-label="NodeAtlas"' in html and "Lavagna Backup" not in html


# ---------------------------------------------------------------- import

def test_roundtrip_zip_keeps_hierarchy_between_new_boards(users, login, boards):
    parent, child = boards
    exported = login(users["anna"]).get(f"/esporta/?id={parent.public_id}&id={child.public_id}").content
    client = login(users["bruno"])
    response = client.post("/importa/", {"file": upload("lavagne.zip", exported)}, follow=True)
    assert "Importate 2 lavagne." in response.content.decode()

    new_parent = Board.objects.get(owner=users["bruno"], name="Sede centrale")
    new_child = Board.objects.get(owner=users["bruno"], name="Filiale Nord")
    assert new_parent.pk != parent.pk and not new_parent.members.exists()
    nodes = {n["id"]: n for n in new_parent.data["nodes"]}
    assert nodes["s1"]["sub"]["board"] == new_child.public_id
    assert nodes["n2"]["ref"]["board"] == new_child.public_id
    assert BoardLink.objects.get(child=new_child).parent == new_parent
    # the originals do not change
    assert BoardLink.objects.get(child=child).parent == parent
    assert BoardVersion.objects.filter(board=new_parent, label="Importata da file").exists()


def test_import_one_brd_drops_outside_subproject(users, login, boards):
    parent, child = boards
    exported = login(users["anna"]).get(f"/esporta/?id={parent.public_id}").content
    response = login(users["anna"]).post("/importa/", {"file": upload("sede.brd", exported)}, follow=True)
    page = response.content.decode()
    assert "Importata «Sede centrale»." in page and "1 sotto-progetto puntava" in page
    copy = Board.objects.filter(name="Sede centrale").exclude(pk=parent.pk).get()
    nodes = {n["id"]: n for n in copy.data["nodes"]}
    assert "sub" not in nodes["s1"]
    assert nodes["n2"]["ref"]["board"] == child.public_id  # link to an existing board: it stays
    assert BoardLink.objects.get(child=child).parent == parent


def test_import_several_files_at_once(users, login, boards):
    parent, child = boards
    client = login(users["anna"])
    one = client.get(f"/esporta/?id={parent.public_id}").content
    two = client.get(f"/esporta/?id={child.public_id}").content
    client.post("/importa/", {"file": [upload("a.brd", one), upload("b.brd", two)]})
    assert Board.objects.filter(owner=users["anna"]).count() == 4
    new_child = Board.objects.filter(name="Filiale Nord").exclude(pk=child.pk).get()
    assert BoardLink.objects.get(child=new_child).parent.name == "Sede centrale"


def test_import_editor_json(users, login):
    legacy = {"app": "lavagna-backup", "version": 1, "kind": "network", "name": "Vecchia", "nodes": [{"id": "a", "type": "switch"}], "edges": []}
    login(users["anna"]).post("/importa/", {"file": upload("vecchia.json", json.dumps(legacy).encode())})
    board = Board.objects.get(name="Vecchia")
    assert board.kind == "network" and board.owner == users["anna"] and board.data["nodes"][0]["id"] == "a"


def test_files_exported_with_the_first_name_of_the_application_are_imported(users, login):
    old = {"format": "lavagna/board", "version": 1, "board": {"id": "x1", "name": "Esportata prima", "kind": "backup"},
           "data": {"nodes": [{"id": "s", "type": "source"}], "edges": []}}
    login(users["anna"]).post("/importa/", {"file": upload("vecchia.brd", json.dumps(old).encode())})
    assert Board.objects.get(name="Esportata prima").data["nodes"][0]["id"] == "s"


def test_bad_file_creates_nothing(users, login, boards):
    good = login(users["anna"]).get(f"/esporta/?id={boards[1].public_id}").content
    response = login(users["anna"]).post(
        "/importa/", {"file": [upload("ok.brd", good), upload("rotto.brd", b"{non json")]}, follow=True)
    page = response.content.decode()
    assert "Importazione non riuscita" in page and "rotto.brd" in page
    assert Board.objects.count() == 2


@pytest.mark.parametrize("content, message", [
    (json.dumps({"format": "nodeatlas/board", "version": 99, "board": {"kind": "network"}, "data": {"nodes": []}}), "versione del formato"),
    (json.dumps({"format": "nodeatlas/board", "version": 1, "board": {"kind": "boh"}, "data": {"nodes": []}}), "tipo di lavagna sconosciuto"),
    (json.dumps({"qualcosa": 1}), "non contiene una lavagna"),
    (json.dumps({"format": "nodeatlas/board", "version": 1, "board": {"kind": "backup"}, "data": {"nodes": "x"}}), "deve essere un elenco"),
])
def test_invalid_documents(users, login, content, message):
    response = login(users["anna"]).post("/importa/", {"file": upload("x.brd", content.encode())}, follow=True)
    assert message in response.content.decode()
    assert not Board.objects.exists()


def test_zip_without_boards_and_oversized_entry(users, login, settings, monkeypatch):
    client = login(users["anna"])
    page = client.post("/importa/", {"file": upload("vuoto.zip", zip_of({"leggimi.txt": "ciao"}))}, follow=True).content.decode()
    assert "non contiene file .brd" in page
    settings.MAX_BOARD_BYTES = 100
    big = json.dumps({"format": "lavagna/board", "version": 1, "board": {"kind": "backup"}, "data": {"nodes": [], "pad": "x" * 500}})
    page = client.post("/importa/", {"file": upload("grande.zip", zip_of({"g.brd": big}))}, follow=True).content.decode()
    assert "troppo grande" in page
    assert not Board.objects.exists()


def test_crafted_cycle_is_broken(users):
    def doc(original, target):
        return archive.Incoming(source=original, name=original, kind="backup", original_id=original, data={
            "nodes": [{"id": "s", "type": "subproject", "sub": {"board": target}}], "edges": []})

    result = archive.import_boards([doc("aaa", "bbb"), doc("bbb", "aaa")], users["anna"])
    assert len(result.boards) == 2 and result.unlinked == 1
    assert BoardLink.objects.count() == 1


def test_import_requires_post_and_login(client, users, login):
    assert client.post("/importa/").status_code == 302  # to the sign-in page
    assert login(users["anna"]).get("/importa/").status_code == 405
