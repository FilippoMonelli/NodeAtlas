"""
Exporting and importing boards as files.

An exported board is a `.brd` file: UTF-8 JSON, readable and diff-friendly.

    {
      "format": "nodeatlas/board",
      "version": 1,
      "exported_at": "2026-10-20T09:30:00+00:00",
      "board": {"id": "a1b2c3d4e5", "name": "…", "kind": "network",
                "created_at": "…", "updated_at": "…"},
      "data": {"nodes": [...], "edges": [...], "vlans": [...], "zones": [...], ...}
    }

Several boards together go into a `.zip` with one `.brd` per board and a `manifest.json`
(list of files). Owner, shares and history are not exported: whoever imports
becomes the owner of new boards. `.json` files saved from the editor are imported too
(File → JSON).

On import, links between boards of the same file or archive (sub-projects and
"link to another board") are redirected to the copies just created; a sub-project
pointing to a board outside the import is removed (the node stays, unlinked).
"""

import io
import json
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .api import validate_board_data
from .models import SUBPROJECT, Board, BoardLink

FORMAT = "nodeatlas/board"
ARCHIVE_FORMAT = "nodeatlas/archive"
LEGACY_FORMATS = {"lavagna/board"}  # files exported when the application was called "Lavagna": still imported
VERSION = 1
EXTENSION = ".brd"
BRD_TYPE = "application/vnd.nodeatlas.board+json"

MAX_UPLOAD_BYTES = 20 * 1024 * 1024        # uploaded file (zip included)
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024      # the whole zip, decompressed
MAX_BOARDS = 200


# ------------------------------------------------------------------------------ export

def file_stem(name: str) -> str:
    """Safe file name (ASCII only) derived from the board name."""
    text = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60].strip("-")
    return text or "board"


def board_document(board: Board) -> dict:
    data = dict(board.data) if isinstance(board.data, dict) else {}
    data["name"] = board.name
    data["kind"] = board.kind
    return {
        "format": FORMAT,
        "version": VERSION,
        "exported_at": timezone.now().isoformat(timespec="seconds"),
        "board": {
            "id": board.public_id,
            "name": board.name,
            "kind": board.kind,
            "created_at": board.created_at.isoformat(timespec="seconds"),
            "updated_at": board.updated_at.isoformat(timespec="seconds"),
        },
        "data": data,
    }


def board_bytes(board: Board) -> bytes:
    return json.dumps(board_document(board), ensure_ascii=False, indent=2).encode("utf-8")


def archive_bytes(boards) -> bytes:
    """Zip with one .brd per board (unique file names) and manifest.json."""
    buffer = io.BytesIO()
    used, listed = set(), []
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for board in boards:
            stem, n = file_stem(board.name), 1
            filename = stem + EXTENSION
            while filename in used:
                n += 1
                filename = f"{stem}-{n}{EXTENSION}"
            used.add(filename)
            archive.writestr(filename, board_bytes(board))
            listed.append({"file": filename, "id": board.public_id, "name": board.name, "kind": board.kind})
        manifest = {
            "format": ARCHIVE_FORMAT,
            "version": VERSION,
            "exported_at": timezone.now().isoformat(timespec="seconds"),
            "boards": listed,
        }
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return buffer.getvalue()


# ------------------------------------------------------------------------------ reading

class ArchiveError(Exception):
    """A file cannot be imported: the message is for the user."""


@dataclass
class Incoming:
    source: str               # file name (or the file inside the zip), for messages
    name: str
    kind: str
    data: dict
    original_id: str = ""     # board id on the server it was exported from


@dataclass
class Result:
    boards: list = field(default_factory=list)
    unlinked: int = 0         # sub-projects removed because they pointed outside the import


def _parse_document(raw: bytes, source: str) -> Incoming:
    try:
        doc = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ArchiveError(_("«{file}»: non è un file di lavagna valido (JSON non leggibile).").format(file=source))
    if not isinstance(doc, dict):
        raise ArchiveError(_("«{file}»: non contiene una lavagna.").format(file=source))

    if doc.get("format") == FORMAT or doc.get("format") in LEGACY_FORMATS:
        version = doc.get("version")
        if not isinstance(version, int) or version > VERSION:
            raise ArchiveError(_("«{file}»: versione del formato non supportata, aggiorna l’applicazione.").format(file=source))
        meta = doc.get("board") if isinstance(doc.get("board"), dict) else {}
        data = doc.get("data")
        name, kind, original = meta.get("name"), meta.get("kind"), meta.get("id")
    elif isinstance(doc.get("nodes"), list):
        # .json saved from the editor (File → JSON): the data is the document itself.
        data, name, kind, original = doc, doc.get("name"), doc.get("kind") or Board.Kind.BACKUP, ""
    else:
        raise ArchiveError(_("«{file}»: non contiene una lavagna.").format(file=source))

    problem = validate_board_data(data)  # also the type and the number of nodes and links
    if problem:
        raise ArchiveError(f"«{source}»: {problem}")
    if kind not in Board.Kind.values:
        raise ArchiveError(_("«{file}»: tipo di lavagna sconosciuto.").format(file=source))
    name = Board.clean_name(name, _("Lavagna importata"))
    return Incoming(source=source, name=name, kind=kind, data=dict(data),
                    original_id=original if isinstance(original, str) else "")


def _read_zip(raw: bytes, source: str) -> list[Incoming]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ArchiveError(_("«{file}»: archivio zip non valido.").format(file=source))
    found, total = [], 0
    with archive:
        entries = [i for i in archive.infolist() if not i.is_dir() and i.filename.lower().endswith(EXTENSION)]
        if not entries:
            raise ArchiveError(_("«{file}»: l’archivio non contiene file {ext}.").format(file=source, ext=EXTENSION))
        if len(entries) > MAX_BOARDS:
            raise ArchiveError(_("Troppe lavagne in un’importazione (massimo {n}).").format(n=MAX_BOARDS))
        for info in entries:
            inner = f"{source} › {info.filename}"
            # The declared size can lie: read at most the limit plus one byte.
            with archive.open(info) as handle:
                content = handle.read(settings.MAX_BOARD_BYTES + 1)
            total += len(content)
            if len(content) > settings.MAX_BOARD_BYTES or total > MAX_ARCHIVE_BYTES:
                raise ArchiveError(_("«{file}»: il file è troppo grande.").format(file=inner))
            found.append(_parse_document(content, inner))
    return found


def read_upload(name: str, raw: bytes) -> list[Incoming]:
    """The boards contained in an uploaded file (.brd, .zip or editor .json)."""
    lower = name.lower()
    if raw[:4] == b"PK\x03\x04" or lower.endswith(".zip"):
        return _read_zip(raw, name)
    return [_parse_document(raw, name)]


# ------------------------------------------------------------------------------ import

def _remap(data: dict, mapping: dict[str, str]) -> tuple[dict, int]:
    """Links to boards imported together → new ids. Sub-projects pointing outside: removed."""
    nodes, unlinked = [], 0
    for node in data.get("nodes") or []:
        if isinstance(node, dict):
            node = dict(node)
            sub = node.get("sub")
            if isinstance(sub, dict):
                target = mapping.get(sub.get("board"))
                if target and node.get("type") == SUBPROJECT:
                    node["sub"] = {**sub, "board": target}
                else:
                    node.pop("sub")
                    unlinked += 1
            ref = node.get("ref")
            if isinstance(ref, dict) and ref.get("board") in mapping:
                node["ref"] = {**ref, "board": mapping[ref["board"]]}
        nodes.append(node)
    return {**data, "nodes": nodes}, unlinked


def import_boards(incoming: list[Incoming], user) -> Result:
    """Creates the boards (all or none). The caller has already read and checked the files."""
    if len(incoming) > MAX_BOARDS:
        raise ArchiveError(_("Troppe lavagne in un’importazione (massimo {n}).").format(n=MAX_BOARDS))

    result = Result()
    label = _("Importata da file")
    with transaction.atomic():
        created = [Board.objects.create(owner=user, name=item.name, kind=item.kind) for item in incoming]
        mapping = {}
        for item, board in zip(incoming, created):
            if item.original_id and item.original_id not in mapping:
                mapping[item.original_id] = board.public_id
        for item, board in zip(incoming, created):
            data, unlinked = _remap(item.data, mapping)
            data.update(name=board.name, kind=board.kind)
            # The hierarchy rules (a single parent, no cycles) apply here too:
            # references that would break them are removed, as when restoring a version.
            clean = BoardLink.sanitize(board, data, user)
            unlinked += sum(1 for a, b in zip(data["nodes"], clean["nodes"]) if isinstance(a, dict) and "sub" in a and "sub" not in b)
            board.save_content(clean, board.rev, author=user, label=label, origin="imported")
            result.unlinked += unlinked
            result.boards.append(board)
    return result
