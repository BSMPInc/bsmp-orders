# notes.md — Notes (`notes.html`)

> Read this together with the root `CLAUDE.md`. Deep-dive for the Notes app only.
> App accent: **warm yellow** `--accent:#f7d774` (2026-10-06, was indigo) — yellow is a FILL with dark text
> (`--on-accent`); text/borders on white use `--accent-ink:#8a5d00`. ~1,580 lines.

## What it does

Private per-user notes, kept **as simple as iOS Notes** (owner, 2026-10-06: the old
tags / job links / Daily Log / separate checklist + photo cards were "too much clicking").
Usable on PC and iPhone (Safari → Share → **Add to Home Screen**; the iOS metas and
icons are in the `<head>`).

- **Two panes:** note list on the left (search, grouped Pinned / Today / Yesterday /
  Previous 7 Days / Previous 30 Days / month), one full-page editor on the right.
  Under 760 px it is one pane at a time (`body.nt-editing`), with a "‹ Notes" back button.
  On desktop the newest note opens on load.
- **Everything is in the text:** a note is ONE rich-text page. Its first line is the
  title (a new note starts on a Title line).
- **Toolbar:** Aa (format strip) · checklist · strikethrough · highlight · photo · **scan** · undo / redo · save status · pin · delete.
- **Aa strip** (inline under the toolbar, does not cover the text): Title (h1), Heading
  (h2), Subheading (h3), Body (div), Monospaced (pre); B I U S; bulleted / dashed /
  numbered lists; move left/right. Tab / Shift-Tab indent list lines; Ctrl/Cmd+Shift+L
  = checklist.
- **Checklists** are `<ul class="checklist"><li class="done?">` inside the text; the round
  box is the li's `::before` — a click left of the li's box toggles `done`.
- **Photos** upload (shrunk to ≤2000 px JPEG) to Storage and are inserted as `<img>` at the
  caret; pasting an image does the same. Pasted text comes in as plain text.
- Saves as you type (800 ms debounce, flush on note switch / tab hide).
- **Scan a document** (2026-12-18, `ntScan` / the `sc*` functions): the scan button opens a
  full-screen dark scanner. Photo of a paper page (camera on phone/iPad, picked or dropped file on
  PC) -> the four page corners are found automatically and shown as draggable dots (with a
  magnifier while dragging) -> **Flatten** squares the page up -> pick **Color / Grayscale /
  Black & white / Photo**, turn the page if needed -> **Add page** for more pages -> **Save to
  note**. Each page is saved exactly like a photo (see Data & storage); nothing new in the data.
- **Download scans** (2026-12-28, `ntScanDownload`): a **PDF** button appears in the toolbar (after the
  scan button) only when the open note has scanned pages. One tap puts every scan in the note, in note
  order, into ONE PDF named after the note's title (`<title>.pdf`, or `Scan <date>.pdf` with no title).
  PC: normal download. iPhone / iPad: the share sheet (Save to Files, Mail, Messages, Print); if iOS
  refuses the sheet because the tap is too old, the toast says to tap PDF again (the PDF is kept ready).
  Plain photos (`alt=""`) are left out.

**Privacy model:** every user sees ONLY their own notes. This app deliberately has
**no operator/manager split** — privacy comes from the per-uid data path plus the
matching security rules, not from roles.

## Data & storage

- **Owns RTDB:** `notes/<auth-uid>/<noteId>` (extra **per-user** level). Record (v2):
  `{id, v:2, title, body(html), pinned, createdAt, updatedAt, by}` — `title` = first
  text line of body, kept for the list/search.
- **Older notes (no `v`)** have `title`, `body`, `checklist[]`, `photos[]`, `tags[]`,
  `orderId`, `customer`. They open folded into one page (`legacyHtml()`: title as h1,
  body, checklist as a checklist, photos as images) and are **only rewritten when
  edited**: the save sets `v:2` and nulls `checklist`/`photos` (now inside body).
- Saves use **`update()`, never `set()`**: `pinned`, `tags`, `orderId`, `customer` stay.
- **Daily Log entries** (`kind:'log'`) still live under the same path; the page was
  removed 2026-10-06 and the list filters them out. Data untouched (git history has the UI:
  commits d71dfb7…3bd2e90).
- **Files page** (2026-10-13): photos + PDFs kept to share/download. Each is a record
  under the same path with `kind:'file'`: `{id, kind:'file', name, url, path, type, size,
  createdAt, by}`; `noteList()` skips anything with a `kind`. Share = Web Share API with
  the file (blob fetched when the file opens so the share fires inside the tap; needs the
  Storage CORS that already allows github.io), falls back to sharing / copying the link.
  Delete removes the record, then the Storage object (`ntDeleteFile`).
- **Storage:** photo uploads go under `notes/<uid>/photos/...` (`ntUpload`); Files page
  uploads go under `notes/<uid>/files/...` (`ntUploadFile`, returns `{url,path}`). The
  `notes/{uid}/**` rule allows images only, so PDFs need the extra block:
  ```
  match /notes/{uid}/files/{allPaths=**} {
    allow read: if request.auth != null && request.auth.uid == uid;
    allow create, update: if request.auth != null && request.auth.uid == uid
                          && request.resource.size < 25 * 1024 * 1024
                          && request.resource.contentType.matches('image/.*|application/pdf');
    allow delete: if request.auth != null && request.auth.uid == uid;
  }
  ```
- **Scanned pages are photos:** a JPEG (long side <= 2000 px) under `notes/<uid>/photos/scan-<date>-<time>-pN.jpg`,
  inserted in the body as `<img alt="Scan">`. Same Storage rule as photos, no new record shape.
- No reads of `orders` / `customers` any more. No AI. localStorage: `nt-hl` (last highlight colour),
  `nt-scan-mode` (last scan colour mode).

> ⚠️ **Security rules (server-side, Firebase console) are what make notes private.**
> Both must exist or saves fail silently / privacy breaks:
>
> RTDB, alongside the other app rules:
> ```json
> "notes": {
>   "$uid": {
>     ".read":  "auth != null && auth.uid === $uid",
>     ".write": "auth != null && auth.uid === $uid"
>   }
> }
> ```
> Storage, alongside the existing match blocks:
> ```
> match /notes/{uid}/{allPaths=**} {
>   allow read, write: if request.auth != null && request.auth.uid == uid;
> }
> ```

## Structure / gotchas

- **English-only.** No `t()`/`I18N` map.
- **State:** `NOTES` mirrors `notes/<uid>`; `curId` = open note (null while a new note
  has no text — the first real text claims an id in `ntCapture()`, so empty notes are
  never written); `editing` = the editor pane holds a note.
- **Firebase listener updates only re-render the list** (`renderList()`); the editor is
  rebuilt only on open/new (`buildEditor()`), so live updates never clobber typing.
- **Paragraph separator is `div`** (`defaultParagraphSeparator`). With `p`, Chrome nested
  lists inside `<p>` and Enter stopped leaving lists (found 2026-10-06).
- **Toolbar buttons never take focus** (`keep` = preventDefault on pointerdown/mousedown).
  `restoreSel()` trusts the LIVE caret while the editor is focused; `_lastRange` is only
  for after focus was lost (photo picker). selectionchange fires late, so using
  `_lastRange` first put a fast Enter + tap back on the previous line.
- A Title/Heading tap on a list line takes the line out of the list first; a list tap on
  a heading turns it into Body first (headings can't hold lists).
- Body HTML is lightly sanitized on save (`stripDangerous`); never `esc()` the body.
- **Scanner internals** (all canvas, no library, no AI):
  - `scDetect`: on a ~420 px copy, marks sharp changes (gradient of log brightness, so dim areas count
    the same), floods in from the photo's border through everything smooth, and what stays unflooded is
    the page; convex hull -> largest 4-corner shape -> a line fitted to each side -> corners. Tried at
    four edge strengths, biggest page-like shape that covers the middle of the photo wins. Returns
    `null` (corners start as a plain inset box, hint says to drag them) when the page runs off the
    photo or has no contrast with the table. A global brightness threshold was tried first and failed
    under uneven light: do not go back to it.
  - `scWarp`: perspective warp (8-unknown homography, bilinear). Page proportions come from `scAspect`
    (Zhang & He whiteboard formula), not the side lengths, so a page shot at a steep angle is not
    squashed; within 5% of 8.5 x 11 it snaps to exactly letter.
  - `scEnhance`: per-block paper brightness (80th percentile), max-then-min over the block grid, smooth,
    divide (removes shadows and colour cast), light sharpen, contrast curve per mode.
  - Pages wait as JPEG blobs in `SC.pages` until Save; a failed upload keeps them and Save can be
    tapped again (pages already uploaded are not sent twice).
  - `Add page` opens the camera/picker inside the tap on purpose (iOS only allows that from a tap).
  - Checked 2026-12-18 with generated test photos (7 table colours / angles, corners within ~6 px on a
    1600 px photo), plus one real signed-in save from the preview (upload, record, image loads back).
    NOT yet checked: a real phone photo, iPad/iPhone Safari.
- **Scan PDF internals** (no library): `scanPdfFile` fetches each `<img alt="Scan">` (same `fetch` of the
  Storage URL as the Files page download, so it needs the same Storage CORS), `jpegInfo` reads size /
  channels from the JPEG header, `pdfFromJpegs` writes a PDF 1.4 with each JPEG embedded as it is
  (DCTDecode, no re-compression), one page per scan, long side 11 in, page shape = picture shape. A
  picture that is not a plain JPEG is redrawn as one first (`toJpeg`). `scanBtn()` shows / hides the
  button (editor build, every input, undo / redo).
  Checked 2026-12-28 in the preview, signed out, with generated pages (portrait, landscape, a PNG): the
  3-page PDF opened in pdf.js with the right page sizes and title; xref offsets and stream lengths
  verified. Also run on a real 5-page note (the saved JPEGs, served from a local copy): 5 pages, 1.5 MB,
  rendered correctly. On localhost the button fails with "Failed to fetch": the Storage CORS allows
  only `https://bsmpinc.github.io`, so the fetch itself can only be checked on the live site.
  NOT yet checked: the live site, a real file landing in Downloads in Brave, the iPhone / iPad share sheet.
- Deleting a note removes the record but not its photos in Storage (accepted, same as
  the other apps).
