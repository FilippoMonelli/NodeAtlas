"""
From Markdown to safe HTML.

On top of standard Markdown (tables, fenced code, admonitions, [TOC]):

    [[Page title]]  [[page-slug]]  [[Page|text]]   a page of the same space (a missing page links to "create it")
    [[board:abc123]]  [[board:abc123#node-id]]     a board, or a node of a board (opened centred on it)
    ![alt](file:screen.png)  [manual](file:manual.pdf)   an attachment of the page

The HTML is always cleaned with nh3: whatever the text contains (raw HTML included), only the tags and
attributes listed below survive, with http(s)/mailto or relative addresses.
"""

import re
import xml.etree.ElementTree as etree
from dataclasses import dataclass
from urllib.parse import unquote

import markdown
import nh3
from markdown.extensions import Extension
from markdown.extensions.toc import slugify as toc_slugify
from markdown.inlinepatterns import InlineProcessor
from markdown.treeprocessors import Treeprocessor

WIKILINK = r"\[\[([^\[\]\n|]{1,200}?)(?:\|([^\[\]\n]{1,200}?))?\]\]"
BOARD_TARGET = re.compile(r"^board:([a-z0-9][a-z0-9_-]{0,31})(?:#([\w-]{1,64}))?$")
NODE_ID = re.compile(r"^[\w-]{1,64}$")
FILE_PREFIX = "file:"


@dataclass
class Target:
    url: str
    label: str
    css: str = ""
    title: str = ""


class Context:
    """
    How links are resolved. This base version resolves nothing: it is enough to collect the references
    (see references()). The views use wiki.views.PageContext, which looks pages, boards and files up.
    """

    def __init__(self):
        self.refs: set[tuple[str, str]] = set()

    def page_link(self, target: str) -> Target:
        return Target("#", target)

    def board_link(self, board_id: str, node_id: str) -> Target:
        return Target("#", board_id)

    def attachment_url(self, name: str) -> str | None:
        return None


class WikiLinkProcessor(InlineProcessor):
    def __init__(self, pattern, md, ctx):
        super().__init__(pattern, md)
        self.ctx = ctx

    def handleMatch(self, m, data):
        target, label = m.group(1).strip(), (m.group(2) or "").strip()
        board = BOARD_TARGET.match(target)
        if board:
            node = board.group(2) or ""
            self.ctx.refs.add((board.group(1), node))
            found = self.ctx.board_link(board.group(1), node)
            css = "board-link " + found.css
        else:
            found = self.ctx.page_link(target)
            css = "wiki-link " + found.css
        el = etree.Element("a")
        el.set("href", found.url)
        el.set("class", css.strip())
        if found.title:
            el.set("title", found.title)
        el.text = label or found.label
        return el, m.start(0), m.end(0)


class AttachmentProcessor(Treeprocessor):
    """Turns file:name addresses into the address of the attachment (or marks them as missing)."""

    def __init__(self, md, ctx):
        super().__init__(md)
        self.ctx = ctx

    def run(self, root):
        for el in root.iter():
            attr = "href" if el.tag == "a" else "src" if el.tag == "img" else None
            value = el.get(attr) if attr else None
            if not value or not value.startswith(FILE_PREFIX):
                continue
            url = self.ctx.attachment_url(unquote(value[len(FILE_PREFIX):]).strip())
            if url:
                el.set(attr, url)
            else:
                el.set(attr, "#")
                el.set("class", "broken")


class WikiExtension(Extension):
    def __init__(self, ctx, **kwargs):
        self.ctx = ctx
        super().__init__(**kwargs)

    def extendMarkdown(self, md):
        # Before the standard links (160), so that [[x]] is not read as a reference link.
        md.inlinePatterns.register(WikiLinkProcessor(WIKILINK, md, self.ctx), "wikilink", 175)
        md.treeprocessors.register(AttachmentProcessor(md, self.ctx), "attachments", 5)


def heading_id(value, separator):
    # A prefix keeps heading ids apart from the ids used by the page itself.
    return "h-" + toc_slugify(value, separator)


def to_html(text: str, ctx: Context) -> str:
    md = markdown.Markdown(
        extensions=["tables", "fenced_code", "sane_lists", "admonition", "toc", WikiExtension(ctx)],
        extension_configs={
            "tables": {"use_align_attribute": True},
            "toc": {"slugify": heading_id, "permalink": False},
        },
        output_format="html",
    )
    return clean(md.convert(text or ""))


TAGS = {
    "a", "abbr", "b", "blockquote", "br", "code", "dd", "del", "details", "div", "dl", "dt", "em",
    "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i", "img", "kbd", "li", "mark", "ol", "p", "pre", "s",
    "span", "strong", "sub", "summary", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "u", "ul",
}
HEADING = {"id"}
# "class" is not listed here: CLASSES says which classes each tag may keep.
ATTRIBUTES = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    "td": {"align", "colspan", "rowspan"},
    "th": {"align", "colspan", "rowspan"},
    "ol": {"start"},
    "details": {"open"},
    "abbr": {"title"},
    **{f"h{n}": HEADING for n in range(1, 7)},
}
CLASSES = {
    "a": {"wiki-link", "board-link", "missing", "broken", "node"},
    "img": {"broken"},
    "div": {"toc", "admonition", "note", "info", "tip", "warning", "danger", "important"},
    "p": {"admonition-title"},
}


def clean(html: str) -> str:
    return nh3.clean(
        html, tags=TAGS, attributes=ATTRIBUTES, allowed_classes=CLASSES,
        url_schemes={"http", "https", "mailto"}, link_rel="noopener noreferrer",
    )


def references(text: str) -> set[tuple[str, str]]:
    """(board id, node id or '') cited by the text. Links inside code are not references."""
    ctx = Context()
    to_html(text, ctx)
    return ctx.refs


def plain_excerpt(text: str, query: str = "", length: int = 180) -> str:
    """A short plain-text excerpt of Markdown, around the first match of `query` if given."""
    flat = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text or "")
    flat = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", flat)
    flat = re.sub(r"[#>*_`~|]+", " ", flat)
    flat = re.sub(r"\s+", " ", flat).strip()
    if not query:
        return flat[:length] + ("…" if len(flat) > length else "")
    at = flat.lower().find(query.lower())
    start = max(0, at - length // 3) if at >= 0 else 0
    piece = flat[start:start + length]
    return ("…" if start else "") + piece + ("…" if start + length < len(flat) else "")
