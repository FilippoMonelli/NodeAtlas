#!/usr/bin/env python3
"""
Server-side translated messages (Python and Django templates). The source language is Italian:
the Italian text is the msgid; English lives in locale/en/LC_MESSAGES/django.po (compiled into django.mo).

    python tools/i18n.py update    finds the texts in the code and updates the .po (existing translations are kept)
    python tools/i18n.py compile   builds django.mo from the .po (the .mo is in the repository: the Docker image has no gettext)
    python tools/i18n.py check     exits with an error if a translation is missing or the .mo is out of date

Babel is required (requirements-dev.txt). The JavaScript interface texts are elsewhere: web/js/i18n/.
"""

import ast
import io
import re
import sys
from pathlib import Path

from babel.messages import Catalog, mofile, pofile

ROOT = Path(__file__).resolve().parent.parent
PO = ROOT / "locale" / "en" / "LC_MESSAGES" / "django.po"
MO = PO.with_suffix(".mo")
PY_DIRS = [ROOT / "boards", ROOT / "config", ROOT / "wiki", ROOT / "vault", ROOT / "inventory", ROOT / "scanning", ROOT / "dashboard"]
TEMPLATE_DIRS = [ROOT / "boards" / "templates", ROOT / "wiki" / "templates", ROOT / "vault" / "templates", ROOT / "dashboard" / "templates"]

SINGULAR = {"_", "gettext", "gettext_lazy"}
PLURAL = {"ngettext"}


def python_messages():
    found = {}
    for base in PY_DIRS:
        for path in sorted(base.rglob("*.py")):
            if "migrations" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
                args = [a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else None for a in node.args]
                if name in SINGULAR and args and args[0]:
                    found[args[0]] = f"{path.relative_to(ROOT)}:{node.lineno}"
                elif name in PLURAL and len(args) >= 2 and args[0] and args[1]:
                    found[(args[0], args[1])] = f"{path.relative_to(ROOT)}:{node.lineno}"
    return found


TRANS = re.compile(r"""\{%\s*(?:translate|trans)\s+(?:"([^"]*)"|'([^']*)')""")
BLOCK = re.compile(r"\{%\s*(?:blocktranslate|blocktrans)\b[^%]*%\}(.*?)\{%\s*endblocktrans(?:late)?\s*%\}", re.S)


def template_messages():
    found = {}
    for path in sorted(p for base in TEMPLATE_DIRS for p in base.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        for m in TRANS.finditer(text):
            found[m.group(1) if m.group(1) is not None else m.group(2)] = str(path.relative_to(ROOT))
        for m in BLOCK.finditer(text):
            body = re.sub(r"\{\{\s*(\w+)\s*\}\}", r"%(\1)s", m.group(1).strip())
            found[body.replace("%", "%%") if False else body] = str(path.relative_to(ROOT))
    return found


def wanted():
    return {**python_messages(), **template_messages()}


def load():
    if PO.exists():
        with PO.open("rb") as handle:
            return pofile.read_po(handle, locale="en")
    return Catalog(locale="en", project="NodeAtlas", charset="utf-8")


def update():
    old = load()
    new = Catalog(locale="en", project="NodeAtlas", charset="utf-8", header_comment="# English translation of the server-side texts (Italian is the source language).\n")
    for msgid, where in sorted(wanted().items(), key=lambda kv: str(kv[0])):
        previous = old.get(msgid)
        string = previous.string if previous else ("" if isinstance(msgid, str) else ("", ""))
        new.add(msgid, string=string, locations=[(where.split(":")[0], int(where.split(":")[1]) if ":" in where else 0)])
    with PO.open("wb") as handle:
        pofile.write_po(handle, new, width=120, sort_output=False, include_previous=False)
    missing(new)


def missing(catalog=None):
    catalog = catalog or load()
    bad = []
    for message in catalog:
        if not message.id:
            continue
        strings = message.string if isinstance(message.string, tuple) else (message.string,)
        if not all(strings) or (isinstance(message.id, tuple) and len(strings) < 2):
            bad.append(message.id)
    for msgid in bad:
        print("manca la traduzione:", msgid if isinstance(msgid, str) else msgid[0])
    return bad


def compile_mo():
    with PO.open("rb") as handle:
        catalog = pofile.read_po(handle, locale="en")
    buffer = io.BytesIO()
    mofile.write_mo(buffer, catalog)
    MO.write_bytes(buffer.getvalue())
    print(f"scritto {MO.relative_to(ROOT)}")


def check():
    catalog = load()
    problems = missing(catalog)
    known = {m.id for m in catalog if m.id}
    for msgid in wanted():
        if msgid not in known:
            print("nel codice ma non nel .po:", msgid if isinstance(msgid, str) else msgid[0])
            problems.append(msgid)
    buffer = io.BytesIO()
    mofile.write_mo(buffer, catalog)
    if not MO.exists() or MO.read_bytes() != buffer.getvalue():
        print("django.mo non è aggiornato: python tools/i18n.py compile")
        problems.append("mo")
    return 1 if problems else 0


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "update":
        update()
    elif command == "compile":
        compile_mo()
    elif command == "check":
        sys.exit(check())
    else:
        sys.exit(__doc__)
