"""Other pages in a real browser: backup diagrams and calendar, documentation linked to boards, features off."""

import re

import pytest
from playwright.sync_api import expect

from boards.models import Board
from tests.e2e.test_editor import add, centre, drag, saved, server_data
from wiki.models import Space

pytestmark = pytest.mark.django_db(transaction=True)


def test_backup_diagram_links_and_calendar(open_page, users):
    board = Board.new(users["anna"], "Backup", "backup")
    page = open_page(users["anna"])
    page.goto(f"/b/{board.public_id}/")
    source = add(page, "source")
    job = add(page, "job")
    x, y = centre(page.locator(f'#layerNodes .node[data-id="{source}"] .body').first)
    drag(page, page.locator(f'#layerNodes .node[data-id="{job}"] .body').first, (x + 320, y))
    # a link starts from the handle on the right edge of the source
    drag(page, page.locator(f'#layerNodes .node[data-id="{source}"] .handle').first,
         page.locator(f'#layerNodes .node[data-id="{job}"] .body').first)
    expect(page.locator("#layerEdges .edge-g")).to_have_count(1)
    saved(page)
    assert [(e["from"], e["to"]) for e in server_data(board)["edges"]] == [(source, job)]

    page.locator("#tabCal").click()
    expect(page.locator("#calView")).to_be_visible()
    expect(page.locator("#boardView")).to_be_hidden()
    page.locator("#tabBoard").click()
    expect(page.locator("#boardView")).to_be_visible()


def test_a_documentation_page_links_a_board(open_page, users):
    board = Board.new(users["anna"], "Sede", "network")
    space = Space.objects.create(owner=users["anna"], name="Procedure IT")
    page = open_page(users["anna"])
    page.goto(f"/docs/{space.public_id}/new/")
    page.fill("input[name=title]", "Rete della sede")
    page.fill("textarea[name=body]", f"Lo schema: [[board:{board.public_id}]]\n\n## Note\n\nTesto *in corsivo*.")
    page.locator("button[name=action][value=save]").click()
    expect(page).to_have_url(re.compile(r"/docs/\w+/pages/[\w-]+/$"))
    expect(page.locator("h2", has_text="Note")).to_be_visible()
    expect(page.locator("em", has_text="in corsivo")).to_be_visible()
    link = page.locator(f'a[href="/b/{board.public_id}/"]').first
    expect(link).to_be_visible()

    # and the board lists the page in its side panel
    link.click()
    expect(page).to_have_url(re.compile(rf"/b/{board.public_id}/$"))
    expect(page.locator("#inspector .docs-list")).to_contain_text("Rete della sede")


def test_the_editor_without_the_optional_features(open_page, users, settings):
    settings.FEATURES = frozenset()  # as in a release that has none of them
    board = Board.new(users["anna"], "Rete", "network")
    page = open_page(users["anna"])
    page.goto("/")
    expect(page.locator('a[href="/vault/"]')).to_have_count(0)
    expect(page.locator('a[href="/dashboard/"]')).to_have_count(0)
    page.goto(f"/b/{board.public_id}/")
    expect(page.locator("#scanBtn")).to_have_count(0)
    node = add(page, "client")
    expect(page.locator("#inspector")).not_to_contain_text("Monitoraggio")
    expect(page.locator(f'#layerNodes .node[data-id="{node}"] .live-dot')).to_have_count(0)
    saved(page)
