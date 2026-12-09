<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="web/img/readme/logo-dark.svg">
    <img alt="NodeAtlas" src="web/img/readme/logo-light.svg" width="360">
  </picture>
</p>

# NodeAtlas - "The atlas of your infrastructure"

**Website:** https://filippomonelli.github.io/NodeAtlas/

An interactive graph board for describing company infrastructure. There are two kinds of board, chosen when the board is created:

- **Backup diagram**: sources, jobs, repositories and offsite copies, with details for each object and a calendar built from the job schedules.
- **Network diagram**: clients (with a type picked from a menu), switches (number of ports, managed / unmanaged), firewalls (number of ports) and access points.

In both, links follow the nodes when you move them. Besides nodes you can draw **zones** (rectangles that group a site, a rack, a building…) and link a node to a node on **another board**.

Next to the boards there is a **Documentation** section: a small wiki with Markdown pages, attachments and links to boards and nodes.

Network diagrams also feed a shared **inventory**: every device drawn is an asset, with the VMs, containers and services it hosts.

It is a **Django** application with user sign-in, many boards with different owners, per-board sharing (edit / read-only) and an admin panel. Data is stored in PostgreSQL (a service in `docker-compose.yml`; to try it locally without Docker it falls back to a SQLite file). The frontend is plain JavaScript (ES modules, no build step).

The interface is available in Italian and English. This document names buttons and menus as they appear in the English interface.

## Getting the project

```bash
git clone https://github.com/FilippoMonelli/NodeAtlas.git
cd NodeAtlas
```

Alternatively, on GitHub: **Code → Download ZIP** and extract the archive.

## Running with Docker

```bash
cp .env.example .env      # set POSTGRES_PASSWORD and the admin username/password
docker compose up -d --build
```

Open http://localhost:8080 and sign in with the admin account from the `.env` file. Other users are created from the `/admin/` panel (Users → Add). `docker compose up` starts the `db` (PostgreSQL 16) and `nodeatlas` services (another one, `caddy`, is optional: see "Built-in proxy for a LAN").
The app starts only once the database responds (healthcheck) and applies migrations by itself. The Postgres port is not published: only the app can reach it. Data lives in two separate volumes: `nodeatlas-pgdata` (database) and `nodeatlas-data` (secret key). `POSTGRES_PASSWORD` is required; without it Compose stops with a message.

### On Windows (Docker Desktop)

1. Install **Docker Desktop** with the WSL 2 engine (the default option) and start it: wait until "Engine running" appears in the bottom left corner.
2. Get the project with `git clone` (see above) or extract the GitHub ZIP into a normal folder (for example `C:\NodeAtlas`), not inside the zip.
3. In PowerShell, inside the folder:

```powershell
Copy-Item .env.example .env
notepad .env                      # set POSTGRES_PASSWORD and the admin password
docker compose up -d --build
docker compose ps                 # db must show "healthy", nodeatlas "running"
docker compose logs -f nodeatlas # to watch migrations and startup (Ctrl+C to exit)
```

4. Open http://localhost:8080. To stop: `docker compose down` (data is kept); `docker compose down -v` also deletes the volumes.

If you save `.env` with an editor that adds odd lines, make sure it does not end up with a `.txt` extension. If you get "Port already in use", change `8080` in `docker-compose.yml`.

### On a network, behind a reverse proxy

The port is published on `127.0.0.1` only. To use the app from other machines, put a reverse proxy with HTTPS in front of it (Caddy, nginx, Traefik) and set in `.env`:

```
DJANGO_ALLOWED_HOSTS=nodeatlas.example.org
DJANGO_CSRF_TRUSTED_ORIGINS=https://nodeatlas.example.org
DJANGO_BEHIND_HTTPS_PROXY=1
```

The proxy must forward the `X-Forwarded-Proto` header. Without HTTPS, passwords travel in clear text: do not expose the app that way.

If the app lives under a sub-path that the proxy does not strip, set `DJANGO_SCRIPT_NAME=/nodeatlas`.

#### Built-in proxy for a LAN (Caddy)

`docker-compose.yml` includes a `caddy` service, off by default, for a LAN without a company CA. Caddy creates its own local CA and signs the certificate for the name or IP address you choose. In `.env`:

```
COMPOSE_PROFILES=proxy
NODEATLAS_HOST=192.168.10.105
DJANGO_ALLOWED_HOSTS=192.168.10.105
DJANGO_CSRF_TRUSTED_ORIGINS=https://192.168.10.105
DJANGO_BEHIND_HTTPS_PROXY=1
```

Then `docker compose up -d` and open `https://192.168.10.105` (port 80 redirects to HTTPS). Ports 80 and 443 must be free on the host.

Until a client trusts Caddy's CA, the browser shows a certificate warning. Copy the root certificate out of the container and install it on each client (Windows: double click → Install certificate → Local machine → "Trusted Root Certification Authorities"; Firefox has its own store: Settings → Certificates → Import):

```bash
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt nodeatlas-ca.crt
```

The root certificate is valid for 10 years and lives in the `caddy-data` volume: if you delete the volume, a new CA is created and must be installed again.

**On the internet** the same service works with a public certificate: set `NODEATLAS_HOST` to a domain whose DNS points to your public IP, forward ports 80 and 443 to the server and set `NODEATLAS_TLS=you@example.org`. Caddy then gets and renews a Let's Encrypt certificate and no client needs to install a CA. Before doing it, keep in mind that sign-in has no limit on attempts (with LDAP, that means Active Directory passwords can be tried from outside) and that diagrams describe your internal network: if the users are colleagues, a VPN is the safer choice.

With HTTPS working for good, `DJANGO_HSTS_SECONDS=31536000` makes browsers refuse plain HTTP and certificate errors for a year. Browsers ignore HSTS for IP addresses, so it only matters with a host name.

Behind the proxy (`DJANGO_BEHIND_HTTPS_PROXY=1`) the client's address is taken from the last entry of `X-Forwarded-For`, which the proxy must set (Caddy and nginx with `proxy_add_x_forwarded_for` do).

### PostgreSQL database: backup and restore

The database is not a file you can copy: use `pg_dump`. From the project folder:

```bash
# Backup (compressed file; you can run it while the app is running)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > nodeatlas-$(date +%F).dump

# Restore into an empty database (e.g. after recreating the volumes with `docker compose down -v`)
docker compose stop nodeatlas
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < nodeatlas-2026-10-07.dump
docker compose start nodeatlas
```

Copying the `nodeatlas-pgdata` volume at file-system level while the database is running does not give a reliable copy: use `pg_dump`. Put the backup command in a schedule (cron) and keep the files off the machine. The secret key (`nodeatlas-data`) is not in the dump: if you lose it, users just have to sign in again. Each board can also be exported as a `.brd` file from the board list (all of them at once too, in a `.zip`) or as JSON from the File menu.

**Database password:** Postgres sets it only when the volume is *first* created. If you later change `POSTGRES_PASSWORD` in `.env`, the app can no longer connect: change it in the database as well (`docker compose exec db psql -U nodeatlas -c "ALTER USER nodeatlas PASSWORD '...'"`) or, only if you do not need the data, recreate the volume.

### Updating to a new version

```bash
git pull
docker compose up -d --build
```

Database migrations are applied at startup; data in the volumes is kept. Take a backup with `pg_dump` (above) before updating.

**Upgrading from the SQLite version:** there is no automatic conversion. You start from an empty database and recreate the users; existing boards are exported from the old instance (as `.brd` from the board list, or as JSON from the File menu) and imported into the new one.

## Running without Docker (development)

You need Python 3 with `venv` and `pip`; for the frontend tests, Node.js as well. On Debian/Ubuntu: `sudo apt install python3-venv python3-pip nodejs npm`.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py createsuperuser
DJANGO_DEBUG=1 python manage.py runserver
```

After every `git pull`, run `pip install -r requirements-dev.txt` and `python manage.py migrate` again: new versions may add dependencies (for example `cryptography`, used for the LDAP password) and tables.

Without `DB_HOST` the app uses a SQLite file in `data/`. To develop against PostgreSQL, set `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` (and `DB_PORT`) before running the commands.

## Network diagrams

- **Client**: type from a menu (desktop PC, laptop, server, printer, IP phone, IP camera, NAS…), IP, MAC, VLAN, location.
- **Switch**: 1 to 96 ports, *managed* or *unmanaged*, model, speed, PoE, management IP.
- **Firewall**: 1 to 48 ports, each with an optional name (WAN, LAN, DMZ…), model, software, IP, WAN connection.
- **Access point**: LAN ports, Wi-Fi standard, SSID, IP, PoE.
- **Radio link** (wireless bridge): model, point-to-point or point-to-multipoint, master/slave role, frequency, capacity, distance, management IP, PoE, location. It has no numbered ports: the radio link to the other end and the cable to the local network both start from the dot on its right edge.
- **Internet / provider** (line, speed, IP, contract), **Router** (1–48 ports), **Server** (1–8 network cards), **Patch panel** (1–96 ports, cable, location) and **IP phone**.
- **Virtual machine** (role, system, IP, MAC, VLAN, vCPU, RAM, disk, platform), **Container** (image, runtime, IP, published ports) and **Service** (software, port, protocol, web address).

**Embedding (what runs on a server).** Drag a virtual machine, a container or a service — or a **Server** node that is really a virtual one — onto the physical server that runs it: it goes *inside* it, drawn as a row in the server's "Hosted" area, and the server grows to make room. A VM can host containers and services, a container can host services, so you can nest them (server → VM → container → service). Each embedded node keeps all its own fields, monitoring and links: click its row to edit it. Drag it out of the server to make it a free node again. The same is in the node's panel, section **Hosted and host**: *Embedded in* to choose (or remove) the host from the keyboard, and *+ Virtual machine / + Container / + Service* to create one directly inside. Moving the server moves what it hosts; copying it copies its guests too; deleting it leaves them on the board as free nodes. In the inventory the embedding is the hierarchy (the guest is "hosted by" its server, takes its site, and a service is checked on its host's address); a server embedded in another one counts as a virtual machine.

Switches, firewalls and access points show numbered ports on the node. To connect, drag from a port (or from the dot on the right edge of a client) to another node or to one of its ports: dropping on the node uses the first free port. **A port can have several links.** On a **patch panel** you can also link two of its own ports (a patch cord): drag from one port to another port of the same panel; the link is drawn as a loop below the panel. Two different ports are required, and this works only for patch panels. Network links have no direction (no arrow) and can be named freely (Trunk, PoE, 10G…); in the link panel you can change the port at each end.

The checks report devices with no links, devices that cannot reach a firewall, and unmanaged switches with several links on the same port (loop risk). The calendar is available only in backup diagrams. A board's kind cannot be changed after it is created.

### VLANs, zones, network checks

- **VLANs**: the "Board" panel (no node selected) lists the VLANs with ID, name, subnet and colour. A link can carry **several VLANs** (for example an 802.1Q trunk): tick all the ones you need in the link panel. With one VLAN the cable takes its colour; with two or more it turns neutral and shows a label with the list ("VLAN 10, 20"). The native VLAN is not specified: it is just a list. If a client names a VLAN (the "VLAN" field) and has an IP outside that VLAN's subnet, or names an undefined VLAN, it shows up in the checks.
- **Duplicate or invalid IPs** are reported on every node with an IP address.
- **Zones**: the "Zone" button in the palette. Drag them by the title or the border and resize them from the bottom right corner; nodes inside follow the zone when you move it. The zone name appears in the inventory.

## Inventory

Every device drawn on a network diagram (not the sub-project nodes, nor the copies kept by a parent board) is also an **asset** of the inventory. The board stays the drawing: each save updates the assets and their "connected to" relations, and a change made in the inventory to something the board also shows (name, IP, MAC, site, notes, check) is written into the board as a new revision ("Updated from the inventory" in the history). A node deleted from the board keeps its asset (marked as removed, with its history): an undo brings it back as it was.

What the board does not hold lives in the inventory, in the **Inventory** section of the node's inspector:

- **kind** (physical server, virtual machine, container, service, switch, router, firewall, access point, client, other): suggested from the node type, can be corrected (a "Server" node that is really a VM);
- **person in charge**, **tags**, **host name**;
- **hosted**: the virtual machines, containers and services that run on a server. On the board they are the nodes *embedded* in it (see "Network diagrams"): changing the host in the inventory moves the node on the board. Only assets with no drawn host keep their guests in the inventory alone;
- **origin**: drawn, imported (bulk import or archive), added by hand;

## Backup diagram checks

Besides the graph checks (sources with no job, jobs with no destination, no offsite copy…) the board checks:

- **3-2-1 rule** for each source: at least 3 copies (original included), on at least 2 kinds of media, 1 of them offsite. The media kind is read from the "Type" / "Provider or media" field of repositories and offsite copies: if it is empty the check says so instead of guessing.
- **RPO**: add a custom field called `RPO` to the source (e.g. `24 h`). It is compared with the longest actual gap between two runs of the jobs protecting it, computed from the calendar over the next 62 days. The **RTO** can only be written down and displayed: the schedules cannot tell how long a restore takes, so it is not checked.
- **Overlapping windows**: two jobs writing to the same repository that overlap in time (using the start time and duration given).
- **Space**: the sum of the "Data to protect" of the sources reaching a repository, compared with its "Capacity" (warning above 70%, error above 100%). It is a rough estimate: it counts one full copy of the data and does **not** account for retention, daily changes, compression or deduplication.

Hand-written values ("3,2 TB", "24 h", "2 gg"…) are parsed leniently; if a value cannot be understood, the check does not fire.

## Documentation and export

From the **File** menu: JSON (save/import the diagram), SVG, **PNG**, **PDF** (one A4 page with title and date), **Inventory (CSV for Excel)** with one row per node and the details of each type, **List of links (CSV)**. The CSV files use semicolons and UTF-8 with BOM, so they open in Italian-locale Excel with a double click; they are not .xlsx files. Cells starting with `=`, `+`, `-` or `@` get a leading apostrophe so they are not run as formulas.

To move whole boards from one server to another, or keep a copy, use the `.brd` export from the board list (see "Exporting and importing boards").

**Linking boards**: in a node's panel, "Link to another board…" (you can only choose among boards you have access to) and then the target node. An icon appears on the node: clicking it opens the other board centred on that node. If you have no access to the target board you get "not found".

## Sub-projects (board hierarchy)

A **Sub-project** node (in the palette, available in both network and backup diagrams) stands for a whole other board, which can in turn contain others: for example "Head office" → "North branch" → "Warehouse".

- **Creating**: add the node, then "Choose the board…" in the panel. Only boards you have access to, that are not already a sub-project of another board and that would not create a cycle are offered. If the board does not exist yet, "Create a new board…" asks only for the name: the new board is empty, of the **same kind** as the one you are in, owned by you, and the node is already linked. You stay where you are; double-click the node to enter it. (If creation succeeds but the link is then refused, the new board stays in the list as an independent board.)
- **Ports**: the node has 1 to 48 numbered ports, like a switch, to attach this level's links (without arrows in network diagrams, with direction in backup diagrams).
- **Entry ports inside the sub-project**: in the node's panel, "Ports in the sub-project" lists the ports with a tick box. A ticked port appears inside the child board as an **Entry port** node (dashed outline, named after the port), to which the child's devices are linked. A port used by a link on this level always appears (its box is ticked and locked). For each port the list shows what is linked to it *outside* (on this level) and *inside* (in the sub-project); hovering a port on the node shows the inside links too. The entry port's name is the port's name: renaming it on either board renames it on both.
- **Copies of linked nodes**: a node linked to a port of the sub-project node (e.g. the firewall on port 3) appears inside the sub-project as a **copy** ("FIREWALL · COPY", dashed outline), already linked to the entry port of that port (a dashed link, same label and same port of the copy). Name, details, notes, additional fields, ports and port names (and schedules, for jobs) are the same on both boards: a change on either side is saved on the other too. Position, links and monitoring stay separate on each board. Changes travel through several levels (a copy linked to a sub-project of the sub-project is copied again).
- **Who decides**: the parent board. Entry ports, copies and their links cannot be deleted inside the sub-project (the panel says how to remove them in the parent): untick the port, or remove the link to the sub-project node, and they disappear from the child (with the child's own links to them). Unlinking the sub-project removes them all. The child board is brought up to date when the parent is saved and whenever the child is opened; each update is a version labelled "Updated from …" (updates from the same person a few minutes apart merge into one). Restoring an old version of a sub-project takes the copies from the parent again, so it never undoes changes made there.
- **Permissions for copies**: a board is only changed by someone who can edit it. If you can edit the parent but not the sub-project, the parent's panel says so and the sub-project is updated the next time someone who can edit it opens it. If you can edit the sub-project but not the parent, copies and entry port names are read-only inside it. If both boards are open at the same time (two tabs, two people), a change arriving from the other board makes the next save report a conflict, as for any change made by someone else.
- **Drawing**: a dashed outline all around (unlike zones, which are coloured rectangles). It shows the linked board's name and how many nodes and links it contains. The node's own name stays whatever you call it.
- **Navigation**: double-clicking the node (or "Open the sub-project" in the panel) opens the child board; breadcrumbs appear at the top (Head office › North branch › …) to go back up, and a click takes you back to the node you started from.
- **Rules**: a board can be a sub-project of *only one* board and there can be no cycles (not even indirect ones). The server refuses a save that breaks these rules and the editor reports it.
- **Permissions**: users without access to the child board see the node as "Access denied", with no name or content, and cannot open it. In the breadcrumbs a level without access shows as "…".
- **Deleting**: if a board is referenced as a sub-project (or contains sub-projects), the list warns (which board it is a sub-project of, and how many sub-projects it contains) and asks for explicit confirmation; the API answers 409 until `?confirm=true` is added. After deletion the node stays and shows "The linked board no longer exists" (broken chain); the children of a deleted board stay as independent boards.
- **Copy, paste, duplicate, import**: the link is not copied (each board has a single parent): the node stays, unlinked. Restoring an old version removes references that would no longer be valid. Importing several boards exported together is the exception: see "Exporting and importing boards".
- **Checks**: a sub-project is a black box. A device linked to a sub-project is not reported as "no path to the firewall", and a source reaching a sub-project is not reported as incomplete (3-2-1 and RPO cannot be computed across levels). Inside a sub-project, entry ports count the same way (the way out); copies are checked like any other node.
- **Not yet**: an "all levels at once" view in a single diagram; for now you navigate one level at a time.

## Documentation (wiki)

**Documentation** in the top bar (or in the user menu) opens the wiki. Pages live in **spaces** (for example "IT procedures", "Head office network", "Supplier manuals"). A space is shared like a board: owner, edit or read-only, from the space's **Share** page. Whoever cannot see a space gets "not found".

- **Pages** are written in Markdown with a toolbar and a preview, side by side or on its own (on a phone the editor starts in write mode). Pages form a tree: pick the parent in "Inside the page", or create a sub-page from a page. The address of a page (`/docs/{space}/pages/{slug}/`) does not change when its title does. **Save and continue** saves and stays in the editor (Ctrl+S does the same).
- **History**: every save goes into the page history (saves by the same person within 10 minutes are grouped; the last 200 versions are kept). A version shows its text and the differences from the current one, and can be restored. If two people edit the same page, whoever saves second sees their text with the differences: saving again makes it the new version.
- **Attachments** (screenshots, PDF manuals, configuration files): from the page or the editor, or by pasting or dropping an image into the text. They go into the database (so into the PostgreSQL backup). PNG, JPEG, WebP, GIF and PDF open in the browser, recognised from their content; everything else is downloaded. The limit is 25 MB per file (`WIKI_MAX_ATTACHMENT_MB`).
- **Search** in the titles and texts of every space you can see, from the Documentation page.
- **Print / PDF** prints the text only, without menus.

Besides standard Markdown (headings, lists, tables, code blocks, `[TOC]`, `!!! warning "Title"` boxes):

| Write | Result |
|---|---|
| `[[Page title]]`, `[[Page title\|text]]` | link to a page of the same space; if it does not exist the link is red and opens a new page with that title |
| `[[board:ID]]`, `[[board:ID#NODE]]` | link to a board, or to a node (the board opens centred on it). In the editor, typing `[[board:` suggests the boards you can open and, after `#`, their nodes: choosing one writes the ID (↑↓, Enter or Tab, Esc). The ID is also in the board address `/b/ID/`, and a node's ID is shown under its name in the node panel |
| `![description](file:image.png)`, `[manual](file:manual.pdf)` | an attachment of the page (the editor writes this line for you after an upload) |

**From the boards**: the side panel of a node (and of the board, when nothing is selected) has a **Documentation** section with the pages that cite it, and **Write a page about this node**: it asks which space (if you have more than one) and opens a new page with the node name as title and the link already written. A page lists its **Linked boards**; a link to a deleted board or node, or to a board you cannot see, is shown struck through and does not reveal its name.

For safety, the HTML produced from the text is filtered (no scripts, frames, styles or event attributes) and the documentation pages are sent with a strict Content-Security-Policy.

Not included yet: the wiki is not part of the `.brd` export, and there is no import from DokuWiki.

## Bulk import of nodes and links

**File → Bulk import…** (requires edit permission) opens a dedicated page, separate from the board:

1. **Download the ODS template** (empty, or with an example already filled in). It has two sheets: **Nodes** (node name, type, ports) and **Links** (source node, source port, target node, target port). Links refer to nodes by name; ports are left empty for nodes without ports. The template has drop-down lists for the type and for node names (they work in LibreOffice; other programs may not show them, the file is still valid).
2. **Upload the filled-in file.** Headers and sheet names must be exactly as in the template (Italian or English); otherwise the file is rejected with a clear message. If there are errors you see a sheet/row/problem table and nothing is saved. If everything is fine a **preview** appears for you to confirm.

Rules: node names are unique (also with respect to those already on the board); "Ports" is a number (e.g. `24`) or a comma-separated list of port names (`Gi1/0/1, Gi1/0/2`); a link's port is its number or name; the "sub-project" type cannot be imported; self-links and duplicate links are not allowed. The file must be ODS (not .xlsx: in Excel use "Save As → OpenDocument"), at most 2 MB.

- **All or nothing**: a file with one error imports nothing. The import **adds** to the existing nodes; it does not change or replace them.
- **Layout**: imported nodes are placed below the existing ones, in layers and deterministically (Internet, firewalls or routers at the top, what they reach below them, at most 6 per row; unlinked nodes at the bottom). It is not a force-directed layout: the same file always gives the same diagram, which you then rearrange by hand. The logic is in `layout()` in `boards/bulk_import.py` and is easy to change.
- **Undo**: the import is a single new version, labelled "Bulk import from file…"; go back from the version history.
- The type table in `boards/bulk_import.py` mirrors the frontend one (`web/js/config.js`); a test compares the two.

## Board list

After signing in you see a **single list** with your own boards and the ones shared with you (each with its kind and, if shared, the owner and your role). At the top:

- **List / Grid**: switches the view.
- **Backup diagram / Network diagram**: two independent toggles that can be turned on and off freely, even both off (empty list, with a message). Each kind shows its number of boards.
- **New board**: opens a panel with the name and an **explicit** choice of kind (nothing preselected; without a choice nothing is created).
- **Import** and **Export**: see below.

The view and toggles are saved in the user's **profile** (`board_view`, `show_backup`, `show_network`) and come back the same at every sign-in, even from another computer. Changes apply immediately, without reloading the page; without JavaScript the buttons still work as a normal form submission.

## Exporting and importing boards

From the board list:

- **Export** on a board downloads a `.brd` file.
- Use the checkboxes on the left of each board (or "Select all") to pick several; **Export selected** downloads a `.zip` (`lavagne-YYYY-MM-DD.zip`) with one `.brd` per board. "Select all" only takes the boards visible with the active filters, and a board hidden by a filter is removed from the selection.
- **Import** accepts one or more `.brd` files, an exported `.zip`, and also the `.json` files saved from the editor (File → JSON).

Read-only access is enough to export. Whoever imports becomes the owner of **new** boards: nothing is overwritten, and owner, shares and version history are not exported. The import is **all or nothing**: if a file is not valid no board is created, and the message says which file and why. Each imported board starts with an "Imported from file" version.

**Links between boards**: if a board and its sub-projects are exported together, after import the new boards are linked to each other like the originals (the same goes for "Link to another board"). A sub-project pointing to a board that is not included gets unlinked (the node stays) and the message says so; the hierarchy rules (a single parent, no cycles) apply here too.

**Limits**: 20 MB per upload, 10 MB per board and 100 MB in total once the zip is decompressed, at most 200 boards at a time; nodes and links have the same limits as in the editor.

### The `.brd` format

A `.brd` file is UTF-8 JSON, readable in any text editor:

```json
{
  "format": "nodeatlas/board",
  "version": 1,
  "exported_at": "2026-10-20T09:30:00+00:00",
  "board": {
    "id": "a1b2c3d4e5",
    "name": "Head office",
    "kind": "network",
    "created_at": "2026-10-01T08:00:00+00:00",
    "updated_at": "2026-10-20T09:12:00+00:00"
  },
  "data": { "nodes": [], "edges": [], "vlans": [], "zones": [] }
}
```

- `kind` is `backup` (backup diagram) or `network` (network diagram).
- `data` is the drawing as the editor saves it (the same content as File → JSON).
- `board.id` is the board's identifier on the server it was exported from: on import it is used only to relink sub-projects exported together, because every imported board gets a new identifier.
- `version` increases if the format changes in an incompatible way; a file with a newer version than the app knows is rejected with a message.

The `.zip` contains the `.brd` files (named after the boards, with `-2`, `-3`… when names repeat) and a `manifest.json` listing them (`format: "nodeatlas/archive"`, plus file, id, name and kind of each board). The manifest is not required on import: every `.brd` in the archive is read.

## Language (Italian / English)

The interface is available in **Italian and English**: buttons, labels, node types, messages, check texts, pages, API error messages and the `/admin/` panel.

- **Where to choose it**: in your profile (click your user name at the top, page `/profilo/`): *Automatic*, *Italiano* or *English*. An administrator can also set it for another user from that user's page in the `/admin/` panel.
- **Automatic** (every user's initial choice): the browser language is used, i.e. English if the browser is set to English, Italian in every other case (also on the sign-in page, before signing in). An explicit choice in the profile applies on any browser or device.
- **What is not translated**: what users write (board and node names, notes, descriptions, link labels, free fields) stays as written. Values picked from a menu (for example the client type "Printer") also stay as saved in the board: only how they are displayed changes. Names the app gives a new item by itself ("New node", "New board") are in the language of whoever creates it at that moment and then stay as plain text. The example loaded from "File → Load the example" follows the language.
- **How to add a language or a text**: the Italian text is the key. In the browser the texts are in `web/js/i18n/` (one file per area, `t('Italian text')`); on the server in `locale/en/LC_MESSAGES/django.po`. After changing a server-side text: `python tools/i18n.py update` (updates the `.po`), translate the empty entries, `python tools/i18n.py compile` (the compiled `.mo` file is in the repository because the Docker image has no gettext). The tests check that no text is missing.

## User profile and theme

At the top right there is a button with the user's picture (or initials) and name. Clicking it opens a small panel with name, email and role on the open board, and from there you reach **Profile and settings**, the **theme**, **Administration** (staff only) and **Sign out**.

- **Theme**: *Automatic* (same as the operating system), *Light* or *Dark*. It is saved in the profile, so it applies on every browser and device, and to all pages, the editor and the `/admin/` panel. From the small panel it changes immediately, without reloading the page (in the editor it does not interrupt saving).
- **Personal details** (page `/profilo/`): first name, last name, email, phone, role or job title. For users who sign in with LDAP, first name, last name and email come from the directory at each sign-in, so they are shown but cannot be edited.
- **Profile picture**: PNG, JPEG, WebP or GIF up to 1 MB, never SVG. The browser crops it to a square and scales it down to 256 pixels before uploading. It is stored in the database, so it is included in `pg_dump` backups, and only its owner can see it.

## Working as a team

- **Version history** (File → Version history…): who saved, when, and what would change by going back to that version. **Restore** creates a new version, so nothing is lost. To avoid filling the history, saves by the same author less than 10 minutes apart are merged; the last 200 versions are kept. Users with read-only access see the history but cannot restore. Versions can also be browsed from `/admin/`.
- **Duplicate** (button in the board list): creates a copy owned by you, with no shares. Useful as a template. Users with read-only access can duplicate a board.
- **Sign-in with Active Directory / LDAP**: see below.

## Quick editing

| Action | How |
|---|---|
| Select several nodes | Shift+click (or Ctrl+click), or Shift+drag on the background for an area; Ctrl+A for all |
| Move several nodes | drag one of the selected nodes |
| Align / distribute | right-hand panel with several nodes selected |
| Copy / paste | Ctrl+C, Ctrl+V (also between boards of the same kind); "Duplicate" in the panel |
| Find a node | `/` or Ctrl+F: by name, IP, location, type, notes |
| Delete | Del |

## Sign-in with Active Directory / LDAP

It is configured **from the admin panel** (`/admin/` → Boards → "LDAP / Active Directory configuration", superusers only), with no restart needed. Alternatively, or as a starting point, with the `LDAP_*` variables in `.env` (options and explanations in `.env.example`).

- **Which configuration applies**: until something is saved from the panel, the `.env` variables apply (the page shows them pre-filled). After the first save **the database configuration** applies and takes precedence even if `.env` says otherwise; turning off "LDAP sign-in enabled" disables LDAP even if `.env` enables it.
- **Service account password**: stored **encrypted** in the database (Fernet, with a key derived from `DJANGO_FIELD_KEY` if set, otherwise from the app's secret key) and never shown or written to the change log. Leaving the field empty keeps the one already saved. This protects the password in database backups; it does not protect against someone with access to the app server, where the key is too. **Warning**: if the secret key is lost or changes (it normally lives in `/data/secret_key`, in the `nodeatlas-data` volume; set `DJANGO_SECRET_KEY` in `.env` to avoid depending on it) the saved password can no longer be read and must be entered again; the page tells you.
- **Test the connection**: the button uses the form values, even unsaved ones, and shows step by step what works: connection and service account bind, reading the search base and, if you enter a test user, looking up that user (with filter and group) and, if you also enter their password (it is not saved), the full sign-in. It does not create users.

How sign-in works:

1. local users created from `/admin/` keep signing in as before;
2. for everyone else the app looks the user up in LDAP (with the service account, or anonymously), then checks the password by binding with the user's DN. Users can sign in with `user.name` or `user.name@domain`;
3. on first sign-in a user is created with no local password and **without** admin permissions (permissions and shares are then granted as for other users); this can be turned off ("Create the user on first sign-in");
4. with a required group, only members of that group can sign in (in Active Directory, nested groups count too);
5. a local user **with a password** cannot be "taken over" with the directory password: they can only sign in with their own;
6. an empty password is never tried (many servers treat it as an anonymous bind);
7. if the LDAP server does not respond, local users can still sign in;
8. a user **blocked** from the panel cannot sign in, even if the directory considers them valid.

**Limitation**: this part has been tested only against a fake LDAP server (ldap3 in mock mode), not against a real Active Directory. Use "Test the connection" with a test user and check the container logs (`docker compose logs nodeatlas`) if something goes wrong.

## Admin panel

`/admin/` ("Administration" link in the user menu for those with permission) looks like the rest of the app: same colours and fonts, light/dark theme and the profile language.

- **Users**: the list shows name and email, **origin** (Local with a password, or Active Directory: a user with no usable password in the app), **status** (Active / Blocked), role, number of boards and last sign-in; you can filter by status, origin and privileges and search by first name, last name, email. The **"Block"** and **"Unblock"** actions work on several users at once. A blocked user can no longer sign in, and an already open session ends at the next request. You cannot block your own user or the last active administrator.
- **LDAP / Active Directory configuration**: see above.
- The rest (boards, versions, sub-projects) is for browsing and corrections: board content is edited in the editor.

## Permissions

| Role | View | Edit | Share and delete |
|---|---|---|---|
| Owner (whoever creates the board) | yes | yes | yes |
| Edit | yes | yes | no |
| Read-only | yes | no | no |

Users without access to a board get "not found", without learning whether it exists. The owner shares from the board's **Share** page; an administrator can manage everything from the `/admin/` panel.

The inventory follows the same roles: an asset is visible to whoever can see its board and editable by whoever can edit it.

If two people edit the same board, whoever saves second sees a warning and chooses whether to reload the version on the server or overwrite it.

## Configuration (environment variables)

| Variable | Meaning |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL connection; without `DB_HOST` SQLite is used (development only). In Compose they are derived from `POSTGRES_*` |
| `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_USER` | credentials of the `db` service (Docker Compose); the password is required |
| `DATA_DIR` | folder for the secret key (and the SQLite file in development); `/data` in the container |
| `DJANGO_SECRET_KEY` | secret key; if missing it is generated and saved in `DATA_DIR/secret_key` |
| `DJANGO_FIELD_KEY` | (optional) key used to encrypt the LDAP password saved in the database; if missing the secret key is used |
| `DJANGO_ALLOWED_HOSTS` | allowed hosts, comma-separated (localhost is always allowed) |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | https origins allowed behind a proxy |
| `DJANGO_BEHIND_HTTPS_PROXY` | `1` enables "secure" cookies and reads `X-Forwarded-Proto` |
| `DJANGO_SCRIPT_NAME` | sub-path |
| `DJANGO_DEBUG` | `1` in development only |
| `APP_NAME` | name of the application shown in page titles, the header logo and the admin (default `NodeAtlas`). The part before the first `-` is drawn in bold in the logo |
| `SOURCE_CODE_URL` | the "Source code" link of the user menu and the sign-in page (default: this project's repository). If you run a modified version, point it to the code of your version: the AGPL asks you to offer it to your users |
| `DJANGO_HSTS_SECONDS` | (optional) enables HSTS for that many seconds; only with HTTPS working for good, ignored for IP addresses |
| `COMPOSE_PROFILES` | `proxy` starts the built-in Caddy proxy |
| `NODEATLAS_HOST` | name or IP address the Caddy proxy serves (it must also be in `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`) |
| `NODEATLAS_TLS` | an e-mail address makes Caddy use Let's Encrypt instead of its local CA |
| `DJANGO_SUPERUSER_USERNAME` / `_PASSWORD` / `_EMAIL` | administrator created at first start (Docker); the email is optional |
| `LDAP_SERVER_URI`, `LDAP_SEARCH_BASE`, … | sign-in with Active Directory / LDAP (see `.env.example`); they apply only until the configuration is saved from the panel |
| `WIKI_MAX_ATTACHMENT_MB` | largest documentation attachment, in MB (default 25) |
| `LDAP_CA_CERTS_FILE` | company CA for the LDAP server certificate |
| `LDAP_VERIFY_TLS` | `0` disables verification of the LDAP server certificate (default: on). For testing only: better to provide the CA with `LDAP_CA_CERTS_FILE` |

Language, theme and list view are not set with environment variables: they are per user, from the profile.

## Structure

```
config/              settings, URLs, optional features (features.py), ASGI (asgi.py) and WSGI
boards/              Django app
  models.py          Board, BoardMember, BoardVersion, BoardLink, UserProfile (language, theme, personal details,
                     picture, list view), LDAPSettings; saving with revision check
  middleware.py      interface language: profile, otherwise browser
  ldap_auth.py       sign-in with Active Directory / LDAP (ldap3), including the configuration test
  ldap_config.py     where the LDAP configuration comes from (panel or .env)
  ldap_admin.py      LDAP configuration page in the admin panel
  crypto.py          encryption of the LDAP password saved in the database
  forms.py           profile form (personal details, picture, language, theme)
  context_processors.py  user data for every page (theme, picture, name)
  bulk_import.py     bulk import: template, checks, layout, apply
  ods.py             reading/writing ODS files (no dependencies)
  archive.py         board export and import (.brd and .zip)
  api.py             JSON API /api/boards/ (used by the frontend)
  mirror.py          sub-projects: entry ports and copies of linked nodes, kept equal on parent and child
  signals.py         board_saved: sent at every save (the inventory follows the drawing)
  views.py           pages: list, editor, sharing, duplicate, delete, bulk import, profile
  admin.py           admin panel (users with origin and blocking, boards, versions, sub-projects)
  templates/         HTML pages (sign-in, list, sharing, editor, import, profile, user menu);
                     admin/base_site.html applies the app's theme and style to the admin panel,
                     admin/boards/ldap_settings.html is the LDAP configuration page
  migrations/
inventory/           Django app: the inventory of the devices drawn on the network diagrams
  models.py          Asset, AssetStatus (check history), Relation, DiscoveredItem, InventoryEvent
  sync.py            drawing -> inventory at every save; inventory -> drawing for the fields both hold
  hierarchy.py       state along the hierarchy (host, VMs, services)
  api.py             JSON API /api/inventory/ (session)
wiki/                Django app for the documentation
  models.py          Space, SpaceMember, Page, PageVersion, Attachment, PageLink (pages → boards and nodes)
  markup.py          Markdown → safe HTML (python-markdown + nh3), [[...]] links and file: attachments
  views.py           spaces, pages, editor, history, attachments, search, links with the boards
  templates/wiki/    HTML pages of the documentation
locale/en/           English translation of the server texts (django.po and compiled django.mo)
web/                 static frontend, served by WhiteNoise
  css/  js/          js/main.js is the editor's entry point; js/page.js = helpers shared by the other pages;
                     js/wiki.js = documentation pages (editor, preview, uploads);
                     js/inspector/ = side panel (widgets.js: shared form fields); js/i18n/ = English texts for the browser;
                     css/admin.css = admin panel style
tools/               i18n.py (server translations), find-italian.mjs (texts not yet translatable), dump-types.mjs (compares types with the importer),
tests/               pytest (backend) and node:test (frontend logic); fixtures/ = ODS/XLSX files for the importer,
Dockerfile, docker-compose.yml, docker-entrypoint.sh, Caddyfile (optional HTTPS proxy)
```

## Pages

The board page paths are in Italian; the documentation and password paths are in English.

| Path | Page |
|---|---|
| `/` | board list |
| `/esporta/?id=…&id=…` | export one board (`.brd`) or several boards (`.zip`) |
| `/importa/` | import `.brd`, `.zip` or `.json` files (POST) |
| `/b/{id}/` | board editor |
| `/b/{id}/condividi/` | sharing (owner only) |
| `/b/{id}/duplica/`, `/b/{id}/elimina/` | duplicate and delete (with confirmation) |
| `/b/{id}/importa/` | bulk import; `importa/template.ods` downloads the template |
| `/profilo/` | profile: personal details, picture, language, theme |
| `/accedi/`, `/esci/` | sign in and sign out |
| `/docs/` | documentation: spaces and search (`?q=`) |
| `/docs/{space}/` | a space: page tree and recent changes; `settings/`, `share/` (owner) |
| `/docs/{space}/new/` | new page (`?parent=`, `?title=`, `?board=&node=`) |
| `/docs/{space}/pages/{slug}/` | a page; `edit/`, `history/`, `history/{version}/`, `files/{file}/` |
| `/docs/new-page/?board=…&node=…` | new page about a board or node: choose the space |
| `/admin/` | admin panel (staff) |

## API

Session authentication; write requests must send the CSRF token in the `X-CSRFToken` header.

| Method | Path | Notes |
|---|---|---|
| GET | `/api/boards/` | accessible boards |
| POST | `/api/boards/` | `{name, kind}` (`backup` or `network`) → 201 |
| GET | `/api/boards/{id}/` | `{id, name, kind, data, rev, role, can_edit, ancestors}`; a sub-project is first brought up to date with its parent (entry ports and copies) |
| PUT | `/api/boards/{id}/` | `{data, base_rev}`; 409 if the revision changed, `?force=true` overwrites; 403 if read-only |
| GET | `/api/boards/{id}/subprojects/` | sub-project status: `ok` (with name, counts, `can_edit` and `ports`: what the child links to each entry port), `denied`, `missing` |
| GET | `/api/boards/{id}/subproject-candidates/` | boards that can be linked as a sub-project (requires edit permission) |
| GET | `/api/boards/{id}/versions/` | history (without content) |
| GET | `/api/boards/{id}/versions/{vid}/` | one version, with content |
| POST | `/api/boards/{id}/versions/{vid}/restore/` | restores (creates a new revision); requires edit permission |
| GET | `/api/inventory/boards/`, `/api/inventory/summary/`, `/api/inventory/map/?board=` | network boards with counts; summary band (`?board=`); what the map draws |
| GET, POST | `/api/inventory/assets/` | assets of the readable boards (`?board=&node=&site=&kind=&state=&q=&tag=`); POST `{board, name, kind, parent, port, …}` adds one (edit permission) |
| GET, PATCH, DELETE | `/api/inventory/assets/{aid}/` | detail (children, relations, events); changes (drawn fields go into the board); DELETE only for assets that are not drawn |
| POST, DELETE | `/api/inventory/relations/`, `…/relations/{rid}/` | `{source, target, kind: depends_on\|connected_to}`; board links are removed from the board |
| GET | `/api/inventory/events/` | timeline: `?board=&after=&before=&kind=&asset=&limit=` |
| GET | `/docs/api/boards/{id}/pages/` | documentation pages (in spaces the user can see) that cite the board, with the node; needs access to the board |
| GET | `/docs/api/link-boards/`, `/docs/api/link-boards/{id}/nodes/` | for the editor suggestions: the boards the user can open; the nodes of one board (`id`, `name`, `type`, `ip`), 404 without access |
| POST | `/docs/{space}/preview/` | `body`, `page` → `{html}`: the editor preview (edit permission) |
| GET | `/api/health` | public, for the healthcheck |

## Tests

```bash
python tools/i18n.py check   # server translations complete and compiled
pytest          # backend: permissions, API, pages, list, profile, sharing, history, sub-projects,
                # bulk import, .brd export/import, inventory, documentation, language, admin panel,
                # LDAP (fake server); uses SQLite
# same suite against PostgreSQL (needs a reachable server; the user must be allowed to create test databases):
DB_HOST=127.0.0.1 DB_NAME=nodeatlas DB_USER=nodeatlas DB_PASSWORD=... pytest
python -m playwright install chromium   # once: the browser of the end-to-end tests (tests/e2e)
pytest -m e2e   # only the end-to-end tests: the real pages in Chromium (sign-in, editor, links, undo, saving,
                # roles, conflicts, calendar, documentation); pytest -m "not e2e" leaves them out
npm install && npm test   # frontend logic (needs Node.js)
npm run lint              # code style of the frontend (ESLint + Prettier); npm run format fixes it
npm run typecheck         # JSDoc types of the frontend (TypeScript, no build step: web/js/types.js); the data
                          # model (store, model, geometry and what they import) is checked in strict mode
```

## What has not been verified

- The **Docker image** was built and started with `docker compose up`, in the release without optional features: the `db` service became healthy, the app applied its migrations, became healthy and answered `/api/health`. Signing in and working in the app inside the container, the optional `caddy` service and the services of the optional features have not been tried there; the app itself was tested with gunicorn and uvicorn started directly.
- PostgreSQL: migrations, the test suite (70 tests at the time), sign-in, creating and saving (with 8 concurrent saves: one goes through, the others get 409) were tested on a **real PostgreSQL 16 started directly**, with gunicorn; in Compose's `postgres:16-alpine` container only the first start was checked (migrations and health check, see above). Backup and restore with `pg_dump`/`pg_restore` were tested there too; the `docker compose exec` commands above were not. The syntax of `docker-compose.yml` was checked with `docker compose config`.
- The **English translation** was not written by a native speaker; it was tested in a browser in English and Italian. The example, messages and node types are translated, but some sentences may sound unnatural. There are no languages other than Italian and English. Texts users have already written in Italian are not translated.
- **Bulk import** was tested with files saved by a real LibreOffice and in the browser; not with Excel, Google Sheets or other programs (Excel does not save ODS with the template's drop-down lists). The automatic layout (in layers) is one possible choice, not the only one.
- LDAP sign-in, and the panel's **connection test**, have not been tested against a real Active Directory (see above): only against a fake server and a server that does not respond. The error texts with hints cover the most common cases, but not all of them.
- **`.brd`/`.zip` export and import** was tested with the automated tests and on a development server (SQLite), with the page viewed in Firefox; not yet with PostgreSQL or with very large archives.
- The **link suggestions** in the documentation editor (`[[board:` and `#`) were checked with automated tests and a simulated editor (jsdom), not yet in a real browser: the position of the list under the cursor has not been seen on screen.
- The PDF was checked with poppler; PNG and PDF depend on the browser drawing the diagram.

## Contributing

See `CONTRIBUTING.md`: how to set up, the checks to run and the license of contributions.

## License

Copyright (C) 2026 Filippo Monelli.

NodeAtlas is free software: you can redistribute it and/or modify it under the terms of the **GNU Affero General Public License, version 3** (AGPL-3.0-only), as published by the Free Software Foundation. It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. The full text is in the `LICENSE` file.

In short: you can use it for any purpose, also commercial, and change it. If you distribute it, or let people use a modified version over a network (for example as an online service), you must make the complete source code of your version available to them under the same license.

This project uses third-party components with their own licenses (Django, gunicorn, whitenoise, psycopg, ldap3 and others); their notices still apply.
