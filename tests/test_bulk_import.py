import json
import shutil
import subprocess
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from boards import bulk_import as bi
from boards.models import Board, BoardMember, BoardVersion
from boards.ods import MAX_ROWS, OdsError, read_ods, write_ods

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
IT = bi.SHEETS["it"]


def workbook(nodes, links, lang="it", extra_headers=None):
    s = bi.SHEETS[lang]
    return write_ods([
        {"name": s["nodes"], "headers": extra_headers or s["nodes_headers"], "rows": nodes},
        {"name": s["links"], "headers": s["links_headers"], "rows": links},
    ])


def parse(data, kind="network", **kw):
    return bi.parse_workbook(BytesIO(data), kind, **kw)


def texts(plan):
    return [p.text for p in plan.problems]


# ---------------------------------------------------------------- ODS
def test_ods_roundtrip():
    data = write_ods([{"name": "A", "headers": ["x", "y"], "rows": [["1", "à & <b>"], [None, "z"]]}])
    sheets = read_ods(BytesIO(data))
    assert sheets["A"][0] == ["x", "y"]
    assert sheets["A"][1][1] == "à & <b>"


@pytest.mark.parametrize("payload,code", [
    (b"not a zip at all", "not_zip"),
    ((FIX / "excel-network.xlsx").read_bytes(), "excel"),
])
def test_ods_rejects_non_ods(payload, code):
    with pytest.raises(OdsError) as e:
        read_ods(BytesIO(payload))
    assert e.value.code == code


def _zip(files, mimetype=b"application/vnd.oasis.opendocument.spreadsheet"):
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        if mimetype is not None:
            z.writestr("mimetype", mimetype)
        for k, v in files.items():
            z.writestr(k, v)
    return buf.getvalue()


def test_ods_wrong_mimetype_and_doctype():
    with pytest.raises(OdsError):
        read_ods(BytesIO(_zip({"content.xml": "<a/>"}, mimetype=b"text/plain")))
    bomb = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>'
    with pytest.raises(OdsError):
        read_ods(BytesIO(_zip({"content.xml": bomb})))


def test_ods_many_trailing_empty_rows_is_cheap():
    ns = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
          'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"')
    xml = (f'<office:document-content {ns}><office:body><office:spreadsheet><table:table table:name="A">'
           '<table:table-row><table:table-cell><text:p>x</text:p></table:table-cell></table:table-row>'
           '<table:table-row table:number-rows-repeated="1048576"/></table:table></office:spreadsheet></office:body>'
           '</office:document-content>')
    sheets = read_ods(BytesIO(_zip({"content.xml": xml})))
    assert len(sheets["A"]) <= MAX_ROWS + 1


# ---------------------------------------------------------------- parse
@pytest.mark.parametrize("name,lang,nodes,links", [
    ("libreoffice-network.ods", "it", 7, 6),
    ("libreoffice-network-en.ods", "en", 7, 6),
])
def test_libreoffice_saved_files_are_accepted(name, lang, nodes, links):
    plan = parse((FIX / name).read_bytes())
    assert texts(plan) == []
    assert (plan.lang, len(plan.nodes), len(plan.links)) == (lang, nodes, links)


def test_libreoffice_named_ports_and_numeric_names():
    plan = parse((FIX / "libreoffice-named-ports.ods").read_bytes())
    assert texts(plan) == []
    sw = plan.nodes[0]
    assert sw["labels"] == ["Gi1/0/1", "Gi1/0/2", "Gi1/0/3"]
    assert [(l["fp"], l["tp"]) for l in plan.links] == [(1, 2), (3, None), (2, None)]
    assert plan.nodes[2]["name"] == "PC 1"  # spazi tolti


def test_excel_file_rejected_with_hint():
    plan = parse((FIX / "excel-network.xlsx").read_bytes())
    assert len(plan.problems) == 1 and "ODS" in plan.problems[0].text


def test_template_roundtrips_for_both_kinds_and_languages():
    for kind in ("network", "backup"):
        for lang in ("it", "en"):
            assert texts(parse(bi.build_template(kind, lang, example=True), kind, lang=lang)) == [], (kind, lang)
            empty = parse(bi.build_template(kind, lang), kind, lang=lang)
            assert empty.problems  # the empty template contains no nodes


def test_header_mismatch_is_rejected():
    plan = parse(workbook([["A", "Switch", 4]], [], extra_headers=["Nome", "Tipo", "Porte"]))
    assert plan.problems and not plan.nodes


def test_extra_columns_and_missing_sheet():
    data = write_ods([{"name": "Nodi", "headers": IT["nodes_headers"] + ["Extra"], "rows": [["A", "switch", 4, "x"]]}])
    assert parse(data).problems


@pytest.mark.parametrize("row,fragment", [
    (["", "Switch", 4], ""),
    (["A", "Frigorifero", 4], "Frigorifero"),
    (["A", "Sotto-progetto", None], ""),
    (["A", "Switch", 999], ""),
    (["A", "Switch", "Gi1, Gi1"], ""),
    (["A", "Sorgente", None], ""),  # backup type on a network board
])
def test_bad_node_rows(row, fragment):
    plan = parse(workbook([row], []))
    assert plan.problems
    assert fragment in " ".join(texts(plan))
    assert all(p.sheet == "Nodi" for p in plan.problems)


def test_duplicate_names_in_file_and_board():
    assert parse(workbook([["A", "Switch", 4], ["a", "Switch", 4]], [])).problems
    assert parse(workbook([["A", "Switch", 4]], []), existing_names=["a"]).problems


def test_bad_links():
    nodes = [["A", "Switch", 4], ["B", "Switch", 4], ["C", "Client", None]]
    for link in (["A", 1, "Z", None], ["Z", 1, "A", 1], ["A", 1, "A", 2], ["A", 9, "B", 1], ["C", 1, "A", 1]):
        assert parse(workbook(nodes, [link])).problems, link
    dup = parse(workbook(nodes, [["A", 1, "B", 1], ["B", 1, "A", 1]]))
    assert dup.problems  # network: links have no direction, so the reversed duplicate counts


def test_backup_links_are_directed():
    nodes = [["S", "Sorgente", None], ["J", "Job", None]]
    ok = parse(workbook(nodes, [["S", None, "J", None], ["J", None, "S", None]]), "backup")
    assert texts(ok) == []


def test_limits():
    plan = parse(workbook([["A", "Client", None], ["B", "Client", None]], []), max_nodes=1)
    assert plan.problems
    plan = parse(workbook([["A", "Client", None], ["B", "Client", None]], [["A", None, "B", None]]), existing_edges=5, max_edges=5)
    assert plan.problems


def test_english_type_names_accepted():
    plan = parse(workbook([["A", "IP phone", None], ["B", "Switch", 4]], [["A", None, "B", 1]], "en"), lang="en")
    assert texts(plan) == []


# ---------------------------------------------------------------- layout
def boxes(plan):
    rel = bi.layout(plan.nodes, plan.links, plan.kind)
    return {n["name"]: (rel[n["name"]], bi.node_size(n["type"], n["count"])) for n in plan.nodes}


def overlap(a, b):
    (ax, ay), (aw, ah) = a
    (bx, by), (bw, bh) = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def test_layout_no_overlaps_deterministic_and_rooted():
    plan = parse(bi.build_template("network", "it", example=True))
    first = boxes(plan)
    assert first == boxes(plan)
    names = list(first)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert not overlap(first[a], first[b]), (a, b)
    assert first["Internet"][0][1] < first["FW-Sede"][0][1] < first["SW-Core"][0][1]


def test_layout_many_and_disconnected():
    nodes = [[f"PC{i}", "Client", None] for i in range(40)] + [["SW", "Switch", 48]]
    links = [["SW", i + 1, f"PC{i}", None] for i in range(40)]
    plan = parse(workbook(nodes, links))
    assert texts(plan) == []
    b = boxes(plan)
    names = list(b)
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            assert not overlap(b[x], b[y])
    orphan = parse(workbook([["A", "Client", None], ["B", "Client", None]], []))
    assert len(boxes(orphan)) == 2


def test_layout_backup_roots_on_top():
    plan = parse(bi.build_template("backup", "it", example=True), "backup")
    b = boxes(plan)
    ys = [b[n][0][1] for n in ("Server gestionale", "Job notturno", "NAS di sede", "Copia nel cloud")]
    assert ys == sorted(ys) and len(set(ys)) == 4


# ---------------------------------------------------------------- apply
pytestmark_db = pytest.mark.django_db


@pytest.fixture
def board(users):
    return Board.objects.create(owner=users["anna"], name="Rete", kind="network")


@pytest.mark.django_db
def test_apply_places_below_existing_and_keeps_data(users, board):
    board.save_content({"name": "Rete", "kind": "network", "vlans": [{"id": "v1", "name": "X"}], "zones": [{"id": "z"}],
                        "nodes": [{"id": "old", "type": "client", "name": "Vecchio", "x": 100, "y": 500}], "edges": []},
                       board.rev, author=users["anna"])
    plan = parse((FIX / "libreoffice-network.ods").read_bytes(), existing_names=["Vecchio"])
    rev = board.rev
    assert bi.apply_plan(board, plan, users["anna"]) == (7, 6)
    board.refresh_from_db()
    assert board.rev == rev + 1
    assert board.data["vlans"] and board.data["zones"]
    new = [n for n in board.data["nodes"] if n["id"] != "old"]
    assert len(new) == 7 and all(n["y"] > 500 for n in new)
    assert len({n["id"] for n in board.data["nodes"]}) == 8
    ids = {n["id"] for n in board.data["nodes"]}
    assert all(e["from"] in ids and e["to"] in ids and e["vlans"] == [] for e in board.data["edges"])
    sw = next(n for n in new if n["name"] == "SW-Core")
    assert sw["ports"] == 24 and len(sw["portLabels"]) == 24 and sw["fields"]["mgmt"] == "Managed"
    assert "Importazione massiva" in BoardVersion.objects.filter(board=board).order_by("-id").first().label


@pytest.mark.django_db
def test_apply_conflict_and_atomic(users, board):
    plan = parse(workbook([["A", "Client", None]], []))
    bi.apply_plan(board, plan, users["anna"])
    rev = Board.objects.get(pk=board.pk).rev
    with pytest.raises(bi.ImportConflict):
        bi.apply_plan(board, plan, users["anna"])
    assert Board.objects.get(pk=board.pk).rev == rev


# ---------------------------------------------------------------- views
def upload(client, board, data, name="f.ods"):
    return client.post(f"/b/{board.public_id}/importa/", {"file": SimpleUploadedFile(name, data)})


@pytest.mark.django_db
def test_permissions(users, login, client, board):
    url = f"/b/{board.public_id}/importa/"
    assert client.get(url).status_code == 302  # anonimo → login
    assert login(users["bruno"]).get(url).status_code == 404
    BoardMember.objects.create(board=board, user=users["bruno"], role="viewer")
    assert client.get(url).status_code in (403, 404)
    assert client.get(url + "template.ods").status_code in (403, 404)
    BoardMember.objects.filter(user=users["bruno"]).update(role="editor")
    assert client.get(url).status_code == 200


@pytest.mark.django_db
def test_template_download(users, login, board):
    c = login(users["anna"])
    r = c.get(f"/b/{board.public_id}/importa/template.ods?example=1")
    assert r.status_code == 200 and "spreadsheet" in r["Content-Type"] and "attachment" in r["Content-Disposition"]
    assert "Nodi" in read_ods(BytesIO(r.content))
    r = c.get(f"/b/{board.public_id}/importa/template.ods", HTTP_ACCEPT_LANGUAGE="en")
    assert "Nodes" in read_ods(BytesIO(r.content))


@pytest.mark.django_db
def test_preview_then_confirm_once(users, login, board):
    c = login(users["anna"])
    data = (FIX / "libreoffice-network.ods").read_bytes()
    r = upload(c, board, data)
    assert r.status_code == 200 and b"SW-Core" in r.content
    board.refresh_from_db()
    assert board.data.get("nodes", []) == []  # the preview does not save
    r = c.post(f"/b/{board.public_id}/importa/", {"action": "confirm"})
    assert r.status_code == 302
    board.refresh_from_db()
    assert len(board.data["nodes"]) == 7 and len(board.data["edges"]) == 6
    rev = board.rev
    c.post(f"/b/{board.public_id}/importa/", {"action": "confirm"})  # secondo invio: anteprima scaduta
    board.refresh_from_db()
    assert board.rev == rev


@pytest.mark.django_db
def test_errors_leave_board_untouched(users, login, board):
    c = login(users["anna"])
    for payload in (b"garbage", (FIX / "excel-network.xlsx").read_bytes(), workbook([["A", "Frigo", 1]], [])):
        r = upload(c, board, payload)
        assert r.status_code == 200 and b"import-errors" in r.content
    assert c.post(f"/b/{board.public_id}/importa/", {"action": "confirm"}).status_code == 302
    board.refresh_from_db()
    assert board.data.get("nodes", []) == []
    assert c.post(f"/b/{board.public_id}/importa/").status_code == 302  # no file


@pytest.mark.django_db
def test_failed_upload_discards_previous_preview(users, login, board):
    c = login(users["anna"])
    upload(c, board, (FIX / "libreoffice-network.ods").read_bytes())
    upload(c, board, b"garbage")
    c.post(f"/b/{board.public_id}/importa/", {"action": "confirm"})
    board.refresh_from_db()
    assert board.data.get("nodes", []) == []


@pytest.mark.django_db
def test_editor_import_url_only_for_editors(users, login, board):
    BoardMember.objects.create(board=board, user=users["bruno"], role="viewer")
    assert f"/b/{board.public_id}/importa/" in login(users["anna"]).get(f"/b/{board.public_id}/").content.decode()
    html = login(users["bruno"]).get(f"/b/{board.public_id}/").content.decode()
    assert "/importa/" not in html


# ---------------------------------------------------------------- drift from the JS
@pytest.mark.skipif(not shutil.which("node"), reason="node non disponibile")
def test_types_and_sizes_match_the_javascript():
    def dump(lang):
        return json.loads(subprocess.run(["node", "tools/dump-types.mjs", lang], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    it, en = dump("it"), dump("en")
    for tid, (group, label_it, label_en, ports) in bi.TYPES.items():
        t = it["types"][tid]
        assert t["group"] == group, tid
        assert t["label"] == label_it and en["types"][tid]["label"] == label_en, tid
        assert (t["ports"] and tuple(t["ports"])) == ports, tid
        for count, size in it["sizes"][tid].items():
            assert list(bi.node_size(tid, int(count))) == size, (tid, count)


def test_layout_of_many_unlinked_nodes_is_fast():
    import time

    nodes = [{"name": f"PC-{i}", "type": "client", "count": 0, "labels": []} for i in range(2000)]
    started = time.monotonic()
    positions = bi.layout(nodes, [], "network")
    assert len(positions) == 2000 and time.monotonic() - started < 5
