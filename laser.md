# laser.md — Laser Files (`laser.html`)

> Read this together with the root `CLAUDE.md`. Deep-dive for the Laser Files app only.
> App accent: **electric blue** `--accent:#0066ff`. Built 2026-11-30.

## What it does

The office uploads DXF files; the computer at the laser downloads them.

- **To Cut** — what the laser operator works from. Files waiting to be cut, grouped by
  **material + thickness** (one group = one sheet setup). Each row: Download, Cut.
  "Download all" per group. Files cut in the last 24 hours sit underneath with "Put back".
- **Library** — every current file, filed **Customer → Part number**. "Send to laser" puts a
  file back on To Cut for a repeat order (asks quantity and PO).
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

## Not built yet

- Automatic upload from SolidWorks (watched folder + add-in button).
- Link to an order line in `orders.html`.
- `orders.html` has no app switcher, so there is no link to this app from Orders.
