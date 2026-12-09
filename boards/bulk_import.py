"""
Bulk import of nodes and links from an ODS file (two sheets: nodes and links).

The file is read and checked in full before touching the board: either everything goes in, or nothing changes.
Links: source node, source port, target node, target port; for nodes without ports
the two port columns stay empty. Imported nodes are laid out in layers (see `layout`) below what
is already there, and are then moved by hand.

The node types below mirror web/js/config.js (a test compares them with that file).
"""

import secrets
import unicodedata
from dataclasses import dataclass, field

from django.db import transaction
from django.utils.translation import gettext as _

from .api import MAX_EDGES, MAX_NODES
from .models import SUBPROJECT, Board
from .ods import OdsError, read_ods, write_ods

MAX_NAME = 120
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_PORT_LABELS = 96
LINE_BREAK_AFTER = 6   # nodes per row in the layout
GAP_X, GAP_Y = 60, 90
NODE_W, NODE_H = 236, 88  # same as W and H in web/js/config.js
WIDE_W, WIDE_FROM = 316, 25
PORT_CELL, PORT_STRIP_TOP = 20, 94  # same as web/js/geometry.js

# id: (group/board kind, Italian label, English label, ports (min, max, default) or None)
TYPES = {
    "source": ("backup", "Sorgente", "Source", None),
    "job": ("backup", "Job", "Job", None),
    "repo": ("backup", "Repository", "Repository", None),
    "offsite": ("backup", "Copia offsite", "Offsite copy", None),
    "client": ("network", "Client", "Client", None),
    "switch": ("network", "Switch", "Switch", (1, 96, 24)),
    "firewall": ("network", "Firewall", "Firewall", (1, 48, 4)),
    "ap": ("network", "Access point", "Access point", (1, 4, 1)),
    "radiolink": ("network", "Ponte radio", "Radio link", None),
    "internet": ("network", "Internet / provider", "Internet / provider", None),
    "router": ("network", "Router", "Router", (1, 48, 4)),
    "server": ("network", "Server", "Server", (1, 8, 2)),
    "patchpanel": ("network", "Patch panel", "Patch panel", (1, 96, 24)),
    "phone": ("network", "Telefono IP", "IP phone", None),
    "vm": ("network", "Macchina virtuale", "Virtual machine", None),
    "container": ("network", "Container", "Container", None),
    "service": ("network", "Servizio", "Service", None),
}
SUBPROJECT_LABELS = ("sotto-progetto", "sub-project", "subproject")

# Headers and sheet names: identical to the template's, in the language it was downloaded in.
SHEETS = {
    "it": {"nodes": "Nodi", "links": "Collegamenti",
           "nodes_headers": ["Nome del nodo", "Tipo", "Porte"],
           "links_headers": ["Nodo di partenza", "Porta di partenza", "Nodo di arrivo", "Porta di arrivo"]},
    "en": {"nodes": "Nodes", "links": "Links",
           "nodes_headers": ["Node name", "Type", "Ports"],
           "links_headers": ["From node", "From port", "To node", "To port"]},
}


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).casefold()
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def type_label(type_id: str, lang: str) -> str:
    return TYPES[type_id][1 if lang == "it" else 2]


def types_for(kind: str) -> list[str]:
    return [key for key, spec in TYPES.items() if spec[0] == kind]


def node_size(type_id: str, ports: int) -> tuple[int, int]:
    """Same as nodeSize() in web/js/geometry.js."""
    if not TYPES[type_id][3]:
        return NODE_W, NODE_H
    width = WIDE_W if ports >= WIDE_FROM else NODE_W
    per_row = max(1, (width - 28) // PORT_CELL)
    rows = -(-ports // per_row)
    return width, PORT_STRIP_TOP + rows * PORT_CELL + 8


# ------------------------------------------------------------------------------------------------ template

EXAMPLES = {
    "network": {
        "nodes": [("Internet", "internet", None), ("FW-Sede", "firewall", 4), ("SW-Core", "switch", 24),
                  ("SW-Piano1", "switch", 8), ("AP-Corridoio", "ap", 1), ("PC-Anagrafe-1", "client", None),
                  ("Stampante-Anagrafe", "client", None)],
        "links": [("Internet", None, "FW-Sede", 1), ("FW-Sede", 2, "SW-Core", 24), ("SW-Core", 1, "SW-Piano1", 8),
                  ("SW-Core", 2, "AP-Corridoio", 1), ("SW-Piano1", 1, "PC-Anagrafe-1", None),
                  ("SW-Piano1", 2, "Stampante-Anagrafe", None)],
    },
    "backup": {
        "nodes": [("Server gestionale", "source", None), ("Job notturno", "job", None),
                  ("NAS di sede", "repo", None), ("Copia nel cloud", "offsite", None)],
        "links": [("Server gestionale", None, "Job notturno", None), ("Job notturno", None, "NAS di sede", None),
                  ("NAS di sede", None, "Copia nel cloud", None)],
    },
}


def build_template(kind: str, lang: str, *, example: bool = False) -> bytes:
    lang = lang if lang in SHEETS else "it"
    names = SHEETS[lang]
    types = [type_label(t, lang) for t in types_for(kind)]
    rows_nodes, rows_links = [], []
    if example:
        sample = EXAMPLES[kind]
        rows_nodes = [[n, type_label(t, lang), p] for n, t, p in sample["nodes"]]
        rows_links = [[a, fp, b, tp] for a, fp, b, tp in sample["links"]]
    return write_ods([
        {"name": names["nodes"], "headers": names["nodes_headers"], "rows": rows_nodes, "narrow": (2,),
         "lists": {1: types},
         "list_messages": {1: _("Scegli un tipo dall’elenco: {types}.").format(types=", ".join(types))}},
        {"name": names["links"], "headers": names["links_headers"], "rows": rows_links, "narrow": (1, 3),
         "lists": {0: ("range", names["nodes"], "A"), 2: ("range", names["nodes"], "A")},
         "list_messages": {0: _("Scegli un nodo definito nel primo foglio."), 2: _("Scegli un nodo definito nel primo foglio.")}},
    ])


# -------------------------------------------------------------------------------------------------- reading

@dataclass
class Problem:
    sheet: str
    row: int | None
    text: str


@dataclass
class Plan:
    kind: str
    lang: str
    nodes: list = field(default_factory=list)  # {name, type, ports, labels}
    links: list = field(default_factory=list)  # {from, fp, to, tp}  (fp/tp: port number or None)
    problems: list = field(default_factory=list)


def _ods_message(error: OdsError) -> str:
    if error.code == "excel":
        return _("Questo è un file Excel (.xlsx). Apri il template ODS, compilalo e salvalo come ODS "
                 "(in Excel: File → Salva con nome → OpenDocument Spreadsheet).")
    if error.code == "too_big":
        return _("Il file è troppo grande.")
    if error.code == "too_many_rows":
        return _("Il foglio «{sheet}» ha troppe righe.").format(sheet=error.detail)
    return _("Il file non è un foglio di calcolo ODS valido. Scarica il template e compilalo con LibreOffice "
             "oppure con Excel, salvando in formato ODS.")


def _cell(row, index) -> str:
    return row[index].strip() if index < len(row) else ""


def parse_ports(text: str, spec, type_name: str):
    """(number of ports, port names or [], error or None)."""
    text = (text or "").strip()
    if not spec:
        return 0, [], (_("Il tipo «{type}» non ha porte: lascia vuota la colonna delle porte.").format(type=type_name) if text else None)
    low, high, default = spec
    if not text:
        return default, [], None
    tokens = [t.strip() for part in text.replace(";", ",").replace("\n", ",").split(",") for t in [part] if t.strip()]
    if len(tokens) == 1 and tokens[0].isdigit():
        count = int(tokens[0])
        if not low <= count <= high:
            return 0, [], _("Le porte devono essere un numero tra {min} e {max}, oppure un elenco di nomi separati da virgola.").format(min=low, max=high)
        return count, [], None
    if not tokens or len(tokens) > high:
        return 0, [], _("Le porte devono essere un numero tra {min} e {max}, oppure un elenco di nomi separati da virgola.").format(min=low, max=high)
    seen = set()
    for token in tokens:
        if fold(token) in seen:
            return 0, [], _("Il nome di porta «{port}» è ripetuto.").format(port=token)
        seen.add(fold(token))
    return len(tokens), tokens, None


def resolve_port(node: dict, text: str):
    """(1-based port number or None, error or None)."""
    text = (text or "").strip()
    if not text:
        return None, None
    if not node["count"]:
        return None, _("«{node}» non ha porte: lascia vuota la porta.").format(node=node["name"])
    for number, label in enumerate(node["labels"], start=1):
        if label and fold(label) == fold(text):
            return number, None
    if text.isdigit() and 1 <= int(text) <= node["count"]:
        return int(text), None
    if node["labels"]:
        available = ", ".join(node["labels"][:8]) + ("…" if len(node["labels"]) > 8 else "")
    else:
        available = f"1–{node['count']}"
    return None, _("La porta «{port}» non esiste su «{node}» (porte disponibili: {available}).").format(
        port=text, node=node["name"], available=available)


def parse_workbook(fileobj, kind: str, *, lang: str = "it", existing_names=(), existing_nodes: int = 0,
                   existing_edges: int = 0, max_nodes: int = MAX_NODES, max_edges: int = MAX_EDGES) -> Plan:
    plan = Plan(kind=kind, lang=lang)
    problem = lambda sheet, row, text: plan.problems.append(Problem(sheet, row, text))  # noqa: E731

    try:
        sheets = read_ods(fileobj)
    except OdsError as error:
        problem("", None, _ods_message(error))
        return plan

    # --- sheets: all Italian or all English
    matches = {code: sum(1 for key in ("nodes", "links") if SHEETS[code][key] in sheets) for code in SHEETS}
    best = max(SHEETS, key=lambda code: (matches[code], code == lang))
    names = SHEETS[best]
    plan.lang = best
    if matches["it"] and matches["en"] and matches[best] < 2 and (SHEETS["it"]["nodes"] in sheets or SHEETS["en"]["nodes"] in sheets):
        problem("", None, _("I fogli devono avere i nomi del template: «Nodi» e «Collegamenti» (italiano) oppure «Nodes» e «Links» (inglese)."))
        return plan
    missing = [names[key] for key in ("nodes", "links") if names[key] not in sheets]
    if missing:
        problem("", None, _("Nel file mancano i fogli: {missing}. Fogli trovati: {found}.").format(
            missing=", ".join(f"«{m}»" for m in missing), found=", ".join(f"«{n}»" for n in sheets) or "—"))
        return plan

    # --- headers: identical to the template's
    for key in ("nodes", "links"):
        expected = names[f"{key}_headers"]
        rows = sheets[names[key]]
        header = rows[0] if rows else []
        for index, want in enumerate(expected):
            found = _cell(header, index)
            if found != want:
                problem(names[key], 1, _("Colonna {col}: l’intestazione deve essere «{expected}», nel file c’è «{found}». "
                                         "Le intestazioni devono essere identiche a quelle del template.").format(
                    col=chr(ord("A") + index), expected=want, found=found or _("(vuota)")))
        for index in range(len(expected), len(header)):
            if _cell(header, index):
                problem(names[key], 1, _("La colonna {col} non è prevista dal template.").format(col=chr(ord("A") + index)))
    if plan.problems:
        return plan

    # --- nodes
    by_type = {}
    for type_id in types_for(kind):
        by_type[fold(type_id)] = type_id
        by_type[fold(TYPES[type_id][1])] = type_id
        by_type[fold(TYPES[type_id][2])] = type_id
    allowed = ", ".join(type_label(t, best) for t in types_for(kind))
    taken = {fold(n) for n in existing_names}
    first_row = {}
    index = {}
    node_sheet, link_sheet = names["nodes"], names["links"]
    for number, row in enumerate(sheets[node_sheet][1:], start=2):
        if not row:
            continue
        name, type_text, ports_text = _cell(row, 0), _cell(row, 1), _cell(row, 2)
        extra = [c for c in range(3, len(row)) if _cell(row, c)]
        if extra:
            problem(node_sheet, number, _("Ci sono valori nella colonna {col}, che non è prevista dal template.").format(col=chr(ord("A") + extra[0])))
        errors_before = len(plan.problems)
        if not name:
            problem(node_sheet, number, _("Il nome del nodo è vuoto."))
        elif len(name) > MAX_NAME:
            problem(node_sheet, number, _("Il nome «{name}…» è troppo lungo (massimo {max} caratteri).").format(name=name[:30], max=MAX_NAME))
        elif fold(name) in first_row:
            problem(node_sheet, number, _("Il nome «{name}» è già alla riga {row}.").format(name=name, row=first_row[fold(name)]))
        elif fold(name) in taken:
            problem(node_sheet, number, _("Nella lavagna c’è già un nodo con il nome «{name}».").format(name=name))
        type_id = by_type.get(fold(type_text))
        if not type_text:
            problem(node_sheet, number, _("Il tipo è vuoto. Tipi ammessi: {types}.").format(types=allowed))
        elif type_id is None and fold(type_text) in SUBPROJECT_LABELS:
            problem(node_sheet, number, _("Il tipo «Sotto-progetto» non si importa: si collega a un’altra lavagna dall’editor."))
        elif type_id is None:
            problem(node_sheet, number, _("Tipo «{type}» non riconosciuto. Tipi ammessi: {types}.").format(type=type_text, types=allowed))
        count, labels, port_error = (0, [], None)
        if type_id is not None:
            count, labels, port_error = parse_ports(ports_text, TYPES[type_id][3], type_label(type_id, best))
            if port_error:
                problem(node_sheet, number, port_error)
        if len(plan.problems) == errors_before and name:
            first_row[fold(name)] = number
            node = {"name": name, "type": type_id, "count": count, "labels": labels, "row": number}
            index[fold(name)] = node
            plan.nodes.append(node)
    if not plan.nodes and not any(p.sheet == node_sheet for p in plan.problems):
        problem(node_sheet, None, _("Il foglio «{sheet}» non contiene nessun nodo.").format(sheet=node_sheet))

    # --- links
    seen = {}
    directed = kind != "network"
    for number, row in enumerate(sheets[link_sheet][1:], start=2):
        if not row:
            continue
        a_name, a_port, b_name, b_port = (_cell(row, i) for i in range(4))
        extra = [c for c in range(4, len(row)) if _cell(row, c)]
        if extra:
            problem(link_sheet, number, _("Ci sono valori nella colonna {col}, che non è prevista dal template.").format(col=chr(ord("A") + extra[0])))
        errors_before = len(plan.problems)
        ends = []
        sides = (
            (_("Il nodo di partenza è vuoto."), _("Il nodo di partenza «{name}» non è tra quelli del foglio «{sheet}»."), a_name, a_port),
            (_("Il nodo di arrivo è vuoto."), _("Il nodo di arrivo «{name}» non è tra quelli del foglio «{sheet}»."), b_name, b_port),
        )
        for empty_message, unknown_message, name, port_text in sides:
            node = index.get(fold(name)) if name else None
            if not name:
                problem(link_sheet, number, empty_message)
            elif node is None:
                problem(link_sheet, number, unknown_message.format(name=name, sheet=node_sheet))
            else:
                port, port_error = resolve_port(node, port_text)
                if port_error:
                    problem(link_sheet, number, port_error)
                ends.append((node, port))
        if len(plan.problems) == errors_before and len(ends) == 2:
            (a, fp), (b, tp) = ends
            if a is b:
                problem(link_sheet, number, _("Un collegamento non può unire un nodo a se stesso."))
                continue
            key = (a["name"], fp, b["name"], tp)
            reverse = (b["name"], tp, a["name"], fp)
            twin = seen.get(key) or (None if directed else seen.get(reverse))
            if twin:
                problem(link_sheet, number, _("Questo collegamento è già alla riga {row}.").format(row=twin))
                continue
            seen[key] = number
            plan.links.append({"from": a["name"], "fp": fp, "to": b["name"], "tp": tp, "row": number})

    if len(plan.nodes) + existing_nodes > max_nodes:
        problem("", None, _("Troppi nodi: il file ne ha {n} e la lavagna ne avrebbe {total} (massimo {max}).").format(
            n=len(plan.nodes), total=len(plan.nodes) + existing_nodes, max=max_nodes))
    if len(plan.links) + existing_edges > max_edges:
        problem("", None, _("Troppi collegamenti: il file ne ha {n} e la lavagna ne avrebbe {total} (massimo {max}).").format(
            n=len(plan.links), total=len(plan.links) + existing_edges, max=max_edges))
    return plan


# ------------------------------------------------------------------------------------------------- layout

def layout(nodes: list, links: list, kind: str):
    """
    Relative positions {name: (x, y)}, with the top left corner at (0, 0).

    In layers: at the top the starting nodes (Internet; if there are none the firewalls, then the routers; in backup
    diagrams those with no incoming links), below them what they reach, one layer per "distance". Nodes linked
    to nothing and separate groups come after. Each layer wraps every LINE_BREAK_AFTER nodes and
    each row is centred. It is deterministic: the same file always gives the same diagram (unlike a
    force-directed layout), and it is then arranged by hand.
    """
    order = [n["name"] for n in nodes]
    position = {name: i for i, name in enumerate(order)}
    info = {n["name"]: n for n in nodes}
    neighbours = {name: [] for name in order}
    outgoing = {name: [] for name in order}
    incoming = {name: 0 for name in order}
    for link in links:
        neighbours[link["from"]].append(link["to"])
        neighbours[link["to"]].append(link["from"])
        outgoing[link["from"]].append(link["to"])
        incoming[link["to"]] += 1
    degree = {name: len(set(neighbours[name])) for name in order}

    if kind == "network":
        roots = []
        for wanted in ("internet", "firewall", "router"):  # the first type present acts as the root
            roots = [n for n in order if info[n]["type"] == wanted]
            if roots:
                break
    else:
        roots = [n for n in order if incoming[n] == 0 and outgoing[n]]
    depth = {}
    base = 0

    def spread(starts, follow):
        queue = list(starts)
        for start in starts:
            depth.setdefault(start, base)
        head = 0
        while head < len(queue):
            current = queue[head]
            head += 1
            for nxt in follow[current]:
                if nxt not in depth:
                    depth[nxt] = depth[current] + 1
                    queue.append(nxt)

    spread(roots, outgoing if kind != "network" else neighbours)
    # everything not reached yet: one group at a time, starting from the node with the most links
    while len(depth) < len(order):
        rest = [n for n in order if n not in depth]
        start = max(rest, key=lambda n: (degree[n], -position[n]))
        base = (max(depth.values()) + 1) if depth else 0
        spread([start], neighbours)

    levels = {}
    for name in order:  # the order in the file decides the position within a layer
        levels.setdefault(depth[name], []).append(name)

    lines = []  # [names] per line, layer by layer
    for level in sorted(levels):
        names = levels[level]
        for start in range(0, len(names), LINE_BREAK_AFTER):
            lines.append(names[start:start + LINE_BREAK_AFTER])
    sizes = {name: node_size(info[name]["type"], info[name]["count"]) for name in order}
    widths = [sum(sizes[n][0] for n in line) + GAP_X * (len(line) - 1) for line in lines]
    widest = max(widths) if widths else 0
    positions, y = {}, 0
    for line, width in zip(lines, widths):
        x = (widest - width) // 2
        for name in line:
            positions[name] = (x, y)
            x += sizes[name][0] + GAP_X
        y += max(sizes[n][1] for n in line) + GAP_Y
    return positions


def origin_for(existing_nodes: list) -> tuple[int, int]:
    """Where to put the corner of the new nodes: below the existing ones, aligned to the left."""
    boxes = []
    for node in existing_nodes:
        if not isinstance(node, dict) or node.get("type") not in TYPES and node.get("type") != SUBPROJECT:
            continue
        try:
            x, y = float(node.get("x", 0)), float(node.get("y", 0))
        except (TypeError, ValueError):
            continue
        type_id = node.get("type")
        count = int(node.get("ports") or 0) if isinstance(node.get("ports"), (int, float)) else 0
        height = node_size(type_id, count)[1] if type_id in TYPES else NODE_H + 40
        boxes.append((x, y + height))
    if not boxes:
        return 60, 60
    left = min(x for x, _ in boxes)
    return int(left), int(max(bottom for _, bottom in boxes) + 120)


def new_id(prefix: str) -> str:
    return prefix + secrets.token_hex(4)


def build_items(plan: Plan, existing_nodes: list):
    """Nodes and links in the board format (the browser completes and normalises them on load)."""
    ox, oy = origin_for(existing_nodes)
    relative = layout(plan.nodes, plan.links, plan.kind)
    ids, nodes = {}, []
    for number, spec in enumerate(plan.nodes):
        x, y = relative[spec["name"]]
        node = {
            "id": new_id("n"), "type": spec["type"], "x": ox + x, "y": oy + y, "name": spec["name"],
            "ci": number % 8, "fields": {}, "notes": "", "custom": [],
        }
        if TYPES[spec["type"]][3]:
            node["ports"] = spec["count"]
            node["portLabels"] = (spec["labels"] + [""] * spec["count"])[:spec["count"]]
        if spec["type"] == "switch":
            node["fields"]["mgmt"] = "Managed"
        ids[spec["name"]] = node["id"]
        nodes.append(node)
    edges = [{"id": new_id("e"), "from": ids[link["from"]], "fp": link["fp"], "to": ids[link["to"]], "tp": link["tp"],
              "label": "", "note": "", "vlans": []} for link in plan.links]
    return nodes, edges


class ImportConflict(Exception):
    """While importing, the board changed in an incompatible way (names already taken, too many items)."""


def apply_plan(board: Board, plan: Plan, author) -> tuple[int, int]:
    """Adds the nodes and links to the board, in a single new revision (can be undone from the history)."""

    with transaction.atomic():
        current = Board.objects.select_for_update().get(pk=board.pk)
        data = dict(current.data) if isinstance(current.data, dict) else {}
        nodes = list(data.get("nodes") or [])
        edges = list(data.get("edges") or [])
        taken = {fold(n.get("name", "")) for n in nodes if isinstance(n, dict)}
        clash = [n["name"] for n in plan.nodes if fold(n["name"]) in taken]
        if clash:
            raise ImportConflict(_("Nella lavagna c’è già un nodo con il nome «{name}».").format(name=clash[0]))
        if len(nodes) + len(plan.nodes) > MAX_NODES or len(edges) + len(plan.links) > MAX_EDGES:
            raise ImportConflict(_("La lavagna avrebbe troppi elementi."))
        new_nodes, new_edges = build_items(plan, nodes)
        data.update({"nodes": nodes + new_nodes, "edges": edges + new_edges})
        data.setdefault("name", current.name)
        data.setdefault("kind", current.kind)
        data.setdefault("vlans", [])
        data.setdefault("zones", [])
        label = _("Importazione massiva da file: {nodes} nodi, {links} collegamenti").format(nodes=len(new_nodes), links=len(new_edges))
        current.save_content(data, current.rev, author=author, label=label[:100], origin="imported")
    board.refresh_from_db()
    return len(new_nodes), len(new_edges)
