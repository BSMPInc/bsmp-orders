# laser.md — Laser Files (`laser.html`)

> Read this together with the root `CLAUDE.md`. Deep-dive for the Laser Files app only.
> App accent: **electric blue** `--accent:#0066ff`. Built 2026-11-30.

## What it does

The office uploads DXF files; the computer at the laser downloads them.

- **To Cut** — what the laser operator works from. Files waiting to be cut, grouped by
  **material + thickness** (one group = one sheet setup). Each row: Download, Cut, and a
  small outline of the part (`thumbHtml`; fetched once per file from `laser/previews`).
  "Download all" per group. "Sort by" (`qSort`, `lzSort`) regroups the list: Material (default),
  Customer, or Age (one list, waiting longest first). Files cut in the last 48 hours sit
  underneath with "Put back"; that heading folds shut (`cutShut`). Both choices are remembered
  per computer in localStorage (`lz-qsort`, `lz-cutshut`).
- **Library** — every current file, filed **Customer → Part number**. Opens as a grid of
  customer folders (`libFolder`, `lzFolder`), like the QC drawing library; click a folder for
  its parts (with outlines), "All folders" or the Library tab to go back. A search lists
  matches from every folder. "Send to laser" puts a file back on To Cut for a repeat order
  (asks quantity and PO).
- **Upload** — drop DXFs (anywhere in the app). Customer / PO / material / thickness are set
  once for the batch; part number and rev are read from the file name (`PART_RevB.dxf`),
  and material / thickness can be changed per file.
- **Drawer** — click any row: outline preview, overall size, details, edit, delete, older versions.

## Organization rules

- One record per uploaded file. A file belongs to a **customer + part number**.
- Uploading a file for a customer + part that already has one **replaces** it: the old
  record gets `replacedBy` and drops off To Cut. Old versions stay reachable from the
  newer file's drawer ("Older versions"). Deleting the newer file makes the previous one
  current again.
- Status is only `queue` (on To Cut) or `done` (library only). Downloaded is a stamp
  (`dlAt`/`dlBy`), not a status, so a downloaded file stays on To Cut until marked cut.

## Data & storage

- **RTDB `laser/files/<id>`**: `{id, name, customer, part, rev, material, thick, qty, job, note,
  path, url, size, w, h, units, pv, status, queuedAt, queuedBy, dlAt, dlBy, cutAt, cutBy,
  cuts, replacedBy, createdAt, by}`
- **RTDB `laser/previews/<id>`**: `{d, vb}` — SVG path of the outline. Kept apart so the
  live list stays small; loaded only when a file is opened. Skipped when over 150 KB.
- **Storage `laser/<id>/<file name>`**, uploaded with `contentType: application/dxf`
  (browsers send `.dxf` with no type, and the rule checks it).
- Also reads `customers` (orders) for the customer suggestions.
- Every write is per record (`update` on `laser/files/<id>`). Never `set` the whole list.

### Security rules (Firebase console, not in this repo)

RTDB, alongside the other top-level paths:

```
"laser": { ".read": "auth != null", ".write": "auth != null" },
```

Storage, above the deny-all catch-all:

```
match /laser/{allPaths=**} {
  allow read: if request.auth != null;
  allow create, update: if request.auth != null
                        && request.resource.size < 25 * 1024 * 1024
                        && request.resource.contentType.matches('application/dxf');
  allow delete: if request.auth != null;
}
```

If the RTDB rule is missing the app shows a red banner instead of the list.

## Roles

Operators (`ops.` accounts) can do everything except edit details, take a file off the
list, and delete (`mgr-only`). There is no lock screen: this app is meant for the shop floor.

## Save folder (laser computer)

Sidebar → "Save folder…" picks a folder once (Chrome / Edge only, File System Access API;
the handle is kept in IndexedDB `bsmp-laser`). After that Download writes straight into it,
overwriting a file of the same name. Other browsers fall back to a normal download.
`dirReady()` must run first in the click handler, before any network wait, or the browser
will not show its permission prompt.

## DXF reader (`parseDxf`)

Reads the ENTITIES section only: LINE, CIRCLE, ARC, LWPOLYLINE (with bulges), POLYLINE,
SPLINE (B-spline evaluated, else fit points), ELLIPSE. Blocks (INSERT), text and dimensions
are ignored, so a DXF built from blocks shows "no preview" but still uploads and downloads
unchanged. Size units come from `$INSUNITS` (1 = in, 4 = mm; anything else shows no unit).
The preview is a picture only — the file itself is never modified.

## From SolidWorks (watched folder, added 2026-11-30)

Three pieces, each useful without the next:

1. **Inbox in the app.** A record with `status:'inbox'` shows on the Upload page under
   "From SolidWorks" (dock shows `Upload (n)`), not in To Cut or Library. Filling in the row and
   pressing "Send to laser" / "Library only" (`lzIbGo`) makes it a normal file and applies the
   replace rule. Typed values live in `INBOX_EDIT` until saved, so live updates do not wipe them.
   Records arrive with `pvTodo:true` and no outline; the first signed-in browser that sees one
   reads the DXF and writes the preview + size (`pvBackfill`).
2. **Uploader** `tools/laser-uploader/laser_uploader.py` (Python, standard library only). Watches
   the folder `Laser DXF` in the Windows user folder (not Documents: Documents is inside OneDrive
   on the owner's PC). Each `.dxf` that stops changing is uploaded over Firebase REST (Storage with
   `Content-Type: application/dxf`, then `laser/files/<id>`), then moved to `Laser DXF/Uploaded`
   (kept 30 days). A file whose name is still in the inbox updates that record instead of adding
   a second one. Sign-in is a small window on first run; only the refresh token is kept,
   DPAPI-encrypted, in `%LOCALAPPDATA%/BSMP/LaserUploader/auth.bin`. Log: `uploader.log` beside it.
   Install = double-click `Install Laser Uploader.bat` (Startup shortcut + start now).
   `--signin` asks for the account again, `--once` uploads what is there and exits.
3. **SolidWorks add-in** (`Documents/SolidWorks AutoPdf/src/LaserDxf.cs`, part of BSMP Auto PDF).
   On `FileSavePostNotify` of a part or drawing whose file name ends in `.dxf`, it copies the file
   into the watch folder with a sidecar `<name>.dxf.json` (`customer` = CompanyName, `material`,
   `gauge`, `thickness` in inches, `source`). The uploader turns those into the inbox row's
   starting values. The watch folder path is shared through `%LOCALAPPDATA%/BSMP/laser_watch_folder.txt`.

Not confirmed on a real export yet: whether right-click flat pattern > "Export to DXF / DWG" raises
the save event (File > Save As > DXF should). The add-in logs `Laser DXF: saw ...` when it does.

## Open orders lookup (added 2026-11-30)

The app reads `orders` (never writes it) and keeps the open ones (`status !== 'Invoiced'`, not
archived) trimmed to `{id, customer, po, job, part, rev, desc, qty, due, status}` (`ORDERS`, `ORD`).

- `orderMatches(f)`: customer must agree when the file has one; part matches when the file's part
  number or file name equals, contains, or is contained in the order's `part` or `desc`, compared
  with everything but letters and digits stripped (`sq`).
- `orderAutoMatch()`: a waiting file with no job number and **exactly one** match gets
  `orderId, job, po, due`, plus `qty` and `customer` only where the file has none. Runs in any
  signed-in browser whenever files or orders change.
- Several matches: the To Cut row shows "Pick order (n)"; the drawer's Order section lists them
  with Use buttons, plus a search box over all open orders.
- Unlink writes `orderId:'none'` so the automatic match does not put the same order back.
- `dueOf(f)` reads the live due date from the linked order, else the copied one. To Cut sorts each
  group by due date, then age; a past due date shows red.
- The file's `job` field is the job number and `po` the PO number (a hand upload's "PO / job"
  box goes into `job`).

## Cut Log (added 2026-11-30)

Pressing Cut (To Cut row or the drawer's Mark cut) opens a box asking how many parts were cut
(`lzCut` → `lzCutGo`). It starts at the ordered quantity, takes a whole number (0 allowed) and an
optional note. Nothing is saved until the number is valid.

- **RTDB `laser/cutLog/<id>`**: `{id, fileId, name, part, rev, customer, material, thick, job, po,
  orderId, qtyOrdered, qtyCut, note, at, by}`. Part details are copied in, so a line still reads
  right after the file is edited or deleted. Covered by the existing `laser` rule.
- The log line is written first, then the file gets `status:'done', cutAt, cutBy, cutQty, cutLogId`.
- **Put back** means the Cut press was a mistake: it removes that log line (`cutLogId`).
- **Cut Log page**: newest first, grouped by day with files and parts totals, searchable from the
  top bar, shows the newest 300. "Save as spreadsheet" writes a CSV of everything that matches.
  A quantity below the ordered one shows amber. The file's drawer lists its own "Cut history".
- Deleting a file leaves its log lines.

## Cut count goes to the order's Laser step (added 2026-12-01)

The one thing this app writes into `orders`. When a file tied to an open order is marked cut,
`orderStepApply(orderId, delta, markDone, undoDone)` reads the order fresh, finds its enabled
`Laser` step and, in one multi-path `update` on `orders/<id>`:

- adds the count to `schedule/steps/<i>/qtyDone` (it adds, it does not replace, so a number typed
  in Orders is kept) and stamps `laserAt`, `laserBy` on the step;
- when "Laser step finished for this order" is ticked (ticked by itself once the running total
  reaches the order quantity): `done`, `doneAt`, `completedProcesses`, clears `currentProcess` and
  the step's hold, the same as `applyStepDone` in `orders.html`;
- moves `status` forward only (Received/Confirmed -> In Progress -> Completed), the same rule as
  `autoAdvanceStatus`.

The cut log line then gets `orderAdded` and `orderStepDone`, and **Put back** uses them to take
the count off and un-finish the step. No linked open order, or no enabled Laser step: nothing is
written and the Mark cut box says so. `orders.html` shows a small blue bolt beside a count that
came from here; typing the count by hand there clears the bolt.

## Not built yet

- Cutting short does not keep the file on To Cut for the remainder.
- `orders.html` has no app switcher, so there is no link to this app from Orders.
