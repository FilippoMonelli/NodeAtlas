"""The board editor in a real browser: drawing, links, undo, saving, the side panel, roles, conflicts."""

import re

import pytest
from playwright.sync_api import expect

from boards.models import Board, BoardMember

pytestmark = pytest.mark.django_db(transaction=True)


def saved(page):
    expect(page.locator("#status")).to_have_text("Salvato sul server")


def server_data(board):
    board.refresh_from_db()
    return board.data


def add(page, kind):
    """Adds a node from the palette and returns its id (the new node is selected)."""
    before = set(page.locator("#layerNodes .node").evaluate_all("els => els.map(e => e.dataset.id)"))
    page.locator(f"#palette .pal-btn.ty-{kind}").click()
    expect(page.locator("#layerNodes .node")).to_have_count(len(before) + 1)
    after = page.locator("#layerNodes .node").evaluate_all("els => els.map(e => e.dataset.id)")
    return next(i for i in after if i not in before)


def centre(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def drag(page, source, target):
    """Drags `source` (a locator) onto `target` (a locator, or a point (x, y) in the page)."""
    page.mouse.move(*centre(source))
    page.mouse.down()
    page.mouse.move(*(target if isinstance(target, tuple) else centre(target)), steps=8)
    page.mouse.up()


def test_sign_in_and_create_a_board(open_page, users):
    page = open_page()
    page.goto("/accedi/")
    page.fill("input[name=username]", "anna")
    page.fill("input[name=password]", "pw-annaannaanna")
    page.locator("form button[type=submit]").click()
    expect(page).to_have_url(re.compile(r"/$"))
    page.locator("#newBoard summary").click()
    page.fill("#newBoard input[name=name]", "Sede centrale")
    page.locator("#newBoard input[name=kind][value=network]").check()
    page.locator("#newBoard button[type=submit]").click()
    expect(page).to_have_url(re.compile(r"/b/\w+/$"))
    expect(page.locator("#boardName")).to_have_value("Sede centrale")
    board = Board.objects.get(owner=users["anna"])
    assert board.name == "Sede centrale" and board.kind == "network"


def test_draw_link_undo_redo_and_save(open_page, users):
    board = Board.new(users["anna"], "Rete", "network")
    page = open_page(users["anna"])
    page.goto(f"/b/{board.public_id}/")
    switch = add(page, "switch")
    firewall = add(page, "firewall")
    # put the firewall beside the switch, so the two do not overlap
    x, y = centre(page.locator(f'#layerNodes .node[data-id="{switch}"] .body').first)
    drag(page, page.locator(f'#layerNodes .node[data-id="{firewall}"] .body').first, (x, y - 300))
    saved(page)

    # a link: from a port of the switch to the firewall
    drag(page, page.locator(f'#layerNodes .node[data-id="{switch}"] .port').first,
         page.locator(f'#layerNodes .node[data-id="{firewall}"] .body').first)
    expect(page.locator("#layerEdges .edge-g")).to_have_count(1)
    saved(page)
    data = server_data(board)
    assert {n["id"] for n in data["nodes"]} == {switch, firewall}
    assert [(e["from"], e["to"]) for e in data["edges"]] == [(switch, firewall)]

    page.locator("#undo").click()
    expect(page.locator("#layerEdges .edge-g")).to_have_count(0)
    page.locator("#redo").click()
    expect(page.locator("#layerEdges .edge-g")).to_have_count(1)
    page.keyboard.press("Control+z")
    expect(page.locator("#layerEdges .edge-g")).to_have_count(0)
    saved(page)
    assert server_data(board)["edges"] == []

    page.reload()
    expect(page.locator("#layerNodes .node")).to_have_count(2)
    expect(page.locator("#layerEdges .edge-g")).to_have_count(0)


def test_the_side_panel_edits_the_selected_node(open_page, users):
    board = Board.new(users["anna"], "Rete", "network")
    page = open_page(users["anna"])
    page.goto(f"/b/{board.public_id}/")
    node = add(page, "switch")
    name = page.locator("#inspector").get_by_label("Nome", exact=True)
    name.fill("SW-CORE")
    expect(page.locator(f'#layerNodes .node[data-id="{node}"]')).to_contain_text("SW-CORE")
    saved(page)
    assert [n["name"] for n in server_data(board)["nodes"]] == ["SW-CORE"]

    # straight from the name field: clicking the node gives the keys back to the board
    page.locator(f'#layerNodes .node[data-id="{node}"] .body').first.click()
    page.keyboard.press("Delete")
    expect(page.locator("#layerNodes .node")).to_have_count(0)
    saved(page)
    assert server_data(board)["nodes"] == []


def test_read_only_access(open_page, users):
    board = Board.new(users["anna"], "Rete", "network")
    board.data = {**board.data, "nodes": [{"id": "n1", "type": "switch", "name": "SW1", "x": 200, "y": 200}]}
    board.save()
    BoardMember.objects.create(board=board, user=users["bruno"], role=BoardMember.Role.VIEWER)
    page = open_page(users["bruno"])
    page.goto(f"/b/{board.public_id}/")
    expect(page.locator(".readonly-bar")).to_be_visible()
    expect(page.locator("#layerNodes .node")).to_have_count(1)
    expect(page.locator("#status")).to_have_text("Sola lettura")
    page.locator('#layerNodes .node[data-id="n1"] .body').first.click()
    page.keyboard.press("Delete")
    expect(page.locator("#layerNodes .node")).to_have_count(1)


def test_two_editors_get_a_conflict_instead_of_overwriting(open_page, users):
    board = Board.new(users["anna"], "Rete", "network")
    BoardMember.objects.create(board=board, user=users["bruno"], role=BoardMember.Role.EDITOR)
    anna, bruno = open_page(users["anna"]), open_page(users["bruno"])
    anna.goto(f"/b/{board.public_id}/")
    bruno.goto(f"/b/{board.public_id}/")
    add(anna, "switch")
    saved(anna)
    add(bruno, "firewall")
    expect(bruno.locator("#conflictBar")).to_be_visible()
    expect(bruno.locator("#status")).to_have_text("Conflitto di versione")
    assert [n["type"] for n in server_data(board)["nodes"]] == ["switch"]
    bruno.locator("#conflictReload").click()
    expect(bruno.locator("#layerNodes .node")).to_have_count(1)
