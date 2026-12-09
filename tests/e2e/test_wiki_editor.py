"""The documentation editor in a real browser: toolbar, live preview, link suggestions, attachments, leaving."""

import re

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect

from boards.models import Board
from wiki.models import Page, Space

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def space(users):
    return Space.objects.create(owner=users["anna"], name="Procedure IT")


def test_toolbar_shortcuts_and_live_preview(open_page, users, space):
    page = open_page(users["anna"])
    page.goto(f"/docs/{space.public_id}/new/")
    body = page.locator("textarea[name=body]")
    expect(page.locator(".md-toolbar")).to_be_visible()
    body.fill("titolo")
    body.press("Control+a")
    page.locator("[data-md=h2]").click()
    body.press("End")
    body.type("\n\n")
    page.locator("[data-md=bold]").click()  # nothing selected: a placeholder, selected
    body.type("forte")
    body.press("End")
    body.type("\n\n")
    body.press("Control+i")
    body.type("corsivo")
    expect(body).to_have_value("## titolo\n\n**forte**\n\n*corsivo*")
    preview = page.locator(".md-preview")
    expect(preview.locator("h2")).to_have_text("titolo")
    expect(preview.locator("strong")).to_have_text("forte")
    expect(preview.locator("em")).to_have_text("corsivo")

    page.locator("[data-view=preview]").click()
    expect(page.locator(".editor-panes")).to_have_attribute("data-mode", "preview")
    page.locator("[data-view=write]").click()
    expect(page.locator(".editor-panes")).to_have_attribute("data-mode", "write")

    # Ctrl+S saves and stays in the editor
    page.fill("input[name=title]", "Appunti")
    body.press("Control+s")
    expect(page).to_have_url(re.compile(r"/pages/appunti/edit/$"))
    # (a form sends its line ends as CRLF)
    assert Page.objects.get(space=space).body.replace("\r\n", "\n") == "## titolo\n\n**forte**\n\n*corsivo*"


def test_board_and_node_suggestions(open_page, users, space):
    board = Board.new(users["anna"], "Sede centrale", "network")
    board.data = {**board.data, "nodes": [{"id": "fw1", "type": "firewall", "name": "FW-EDGE", "x": 0, "y": 0}]}
    board.save()
    Board.new(users["bruno"], "Di Bruno", "network")  # not hers: never suggested
    page = open_page(users["anna"])
    page.goto(f"/docs/{space.public_id}/new/")
    body = page.locator("textarea[name=body]")
    body.click()
    page.locator("[data-md=board]").click()
    box = page.locator(".link-suggest")
    expect(box).to_be_visible()
    expect(box.locator("li[role=option]")).to_have_count(1)
    expect(box).to_contain_text("Sede centrale")
    body.type("sede")
    body.press("Enter")
    expect(body).to_have_value(f"[[board:{board.public_id}]]")
    body.type("#fw")
    expect(box).to_contain_text("FW-EDGE")
    body.press("Enter")
    expect(body).to_have_value(f"[[board:{board.public_id}#fw1]]")
    expect(box).to_be_hidden()
    body.type(" [[board:zzz")
    expect(box).to_contain_text("Nessuna lavagna trovata.")
    body.press("Escape")
    expect(box).to_be_hidden()


def test_attachments_and_unsaved_changes(open_page, users, space, tmp_path):
    page = open_page(users["anna"])
    page.goto(f"/docs/{space.public_id}/new/")
    page.fill("input[name=title]", "Manuale")
    page.locator("textarea[name=body]").fill("Testo")
    page.locator("button[name=action][value=continue]").click()
    expect(page).to_have_url(re.compile(r"/pages/manuale/edit/$"))

    pdf = tmp_path / "manuale.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%\xe2\xe3\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
    page.locator("input[data-upload]").set_input_files(str(pdf))
    expect(page.locator(".upload-status")).to_contain_text("1")
    # the link goes where the cursor is: at the start, in a page just opened
    expect(page.locator("textarea[name=body]")).to_have_value(re.compile(r"^\[manuale\.pdf\]\(file:manuale\.pdf\)\n+Testo"))

    # leaving with unsaved changes asks first
    asked = []
    page.on("dialog", lambda dialog: (asked.append(dialog.type), dialog.dismiss()))
    with pytest.raises(PlaywrightError):  # declined: the page stays
        page.goto(f"/docs/{space.public_id}/")
    assert asked == ["beforeunload"]
    expect(page).to_have_url(re.compile(r"/pages/manuale/edit/$"))
