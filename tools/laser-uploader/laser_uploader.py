"""BSMP Laser Uploader - sends every DXF dropped in the watch folder to the Laser Files app.

Runs quietly in the background on the SolidWorks computer (started at sign-in by a Startup shortcut).

  watch folder   "Laser DXF" in your user folder      any .dxf saved here is uploaded within a few seconds
  after upload   "Laser DXF/Uploaded"                 the file is moved here (kept 30 days)
  log            %LOCALAPPDATA%\\BSMP\\LaserUploader\\uploader.log

Each file becomes a record at laser/files/<id> with status "queue", so it shows on the To Cut list right away;
rows missing customer, material or thickness are marked "Needs details" there.

Details can ride along in a sidecar file "<name>.dxf.json" written by the SolidWorks add-in:
  {"part": "...", "rev": "...", "customer": "...", "material": "...", "gauge": "16 ga (.060)", "thickness": 0.06}

Sign-in: the first run asks for a BSMP app email + password in a small window. Only Firebase's refresh
token is kept, encrypted for this Windows user (DPAPI). The password is never stored.

Commands:  laser_uploader.py            run (what the Startup shortcut does)
           laser_uploader.py --install  add the Startup shortcut and start it now
           laser_uploader.py --signin   forget the saved sign-in and ask again
           laser_uploader.py --once     upload what is in the folder now, then exit

Python standard library only.
"""
import base64
import ctypes
import ctypes.wintypes as wt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API_KEY = "AIzaSyBA2_PQBpNIwdBAzg-EPG-OAyqTtJAFOeg"          # the apps' public web key (same as in the .html files)
DB_URL = "https://bsmp-orders-default-rtdb.firebaseio.com"
BUCKET = "bsmp-orders.firebasestorage.app"
MAX_BYTES = 25 * 1024 * 1024
POLL_SECONDS = 2
KEEP_DAYS = 30

APPDIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "BSMP", "LaserUploader")
AUTH_FILE = os.path.join(APPDIR, "auth.bin")
LOG_FILE = os.path.join(APPDIR, "uploader.log")
# the SolidWorks add-in reads this file to find the watch folder
FOLDER_FILE = os.path.join(os.path.dirname(APPDIR), "laser_watch_folder.txt")


# ---------------------------------------------------------------- small helpers
def log(msg):
    try:
        os.makedirs(APPDIR, exist_ok=True)
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 1024 * 1024:
            os.replace(LOG_FILE, LOG_FILE + ".old")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "  " + msg + "\n")
    except OSError:
        pass
    if sys.stdout:
        try:
            print(msg, flush=True)
        except Exception:
            pass


def watch_folder():
    # in the user's home folder on purpose: Documents is inside OneDrive on this PC, and OneDrive would
    # sync (and briefly lock) every file passing through
    return os.path.join(os.path.expanduser("~"), "Laser DXF")


def who(email):
    n = re.sub(r"^(ops|ofc)[._-]", "", (email or "").split("@")[0], flags=re.I)
    return (n[:1].upper() + n[1:]) if n else "Uploader"


def new_id():
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"

    def b36(n):
        s = ""
        while n:
            n, r = divmod(n, 36)
            s = digits[r] + s
        return s or "0"
    return "lz_" + b36(int(time.time() * 1000)) + b36(random.randrange(100000))


def split_name(name):
    base = re.sub(r"\.dxf$", "", name, flags=re.I)
    m = re.match(r"^(.*?)[\s_-]+rev[\s_.-]*([A-Za-z0-9]{1,3})$", base, flags=re.I)
    return (m.group(1).strip(), m.group(2).upper()) if m else (base.strip(), "")


# ---------------------------------------------------------------- Windows DPAPI (encrypts for this Windows user)
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, protect):
    src = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def save_auth(d):
    os.makedirs(APPDIR, exist_ok=True)
    with open(AUTH_FILE, "wb") as f:
        f.write(base64.b64encode(_dpapi(json.dumps(d).encode("utf-8"), True)))


def load_auth():
    try:
        with open(AUTH_FILE, "rb") as f:
            return json.loads(_dpapi(base64.b64decode(f.read()), False).decode("utf-8"))
    except Exception:
        return None


# ---------------------------------------------------------------- HTTP
class HttpError(Exception):
    def __init__(self, status, body):
        Exception.__init__(self, "HTTP %s: %s" % (status, body[:300]))
        self.status = status
        self.body = body


def http(method, url, data=None, headers=None, timeout=90):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode("utf-8", "replace"))


def http_json(method, url, obj=None, headers=None):
    h = dict(headers or {})
    data = None
    if obj is not None:
        data = json.dumps(obj).encode("utf-8")
        h["Content-Type"] = "application/json"
    raw = http(method, url, data, h)
    return json.loads(raw.decode("utf-8")) if raw else None


# ---------------------------------------------------------------- sign-in
class NeedSignIn(Exception):
    pass


class Session:
    def __init__(self):
        self.auth = load_auth() or {}
        self.id_token = None
        self.expires = 0

    @property
    def email(self):
        return self.auth.get("email", "")

    def sign_in(self, email, password):
        r = http_json("POST", "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=" + API_KEY,
                      {"email": email, "password": password, "returnSecureToken": True})
        self.auth = {"email": r.get("email", email), "refresh": r["refreshToken"]}
        save_auth(self.auth)
        self.id_token = r["idToken"]
        self.expires = time.time() + int(r.get("expiresIn", 3600)) - 120

    def token(self):
        if self.id_token and time.time() < self.expires:
            return self.id_token
        if not self.auth.get("refresh"):
            raise NeedSignIn()
        body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": self.auth["refresh"]}).encode()
        try:
            raw = http("POST", "https://securetoken.googleapis.com/v1/token?key=" + API_KEY, body,
                       {"Content-Type": "application/x-www-form-urlencoded"})
        except HttpError as e:
            if e.status in (400, 401, 403):     # password changed, account disabled or token revoked
                log("Saved sign-in no longer works: " + e.body[:200])
                raise NeedSignIn()
            raise
        r = json.loads(raw.decode("utf-8"))
        self.id_token = r["id_token"]
        self.expires = time.time() + int(r.get("expires_in", 3600)) - 120
        if r.get("refresh_token") and r["refresh_token"] != self.auth.get("refresh"):
            self.auth["refresh"] = r["refresh_token"]
            save_auth(self.auth)
        return self.id_token


def ask_sign_in(session, reason=""):
    """Small window for email + password. Returns False if it was closed without signing in."""
    import tkinter as tk
    root = tk.Tk()
    root.title("BSMP Laser Uploader")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    done = {"ok": False}
    pad = {"padx": 14, "pady": 4}
    tk.Label(root, text="Sign in to upload DXF files to the Laser Files app", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, columnspan=2, padx=14, pady=(14, 2), sticky="w")
    tk.Label(root, text=reason or "Use a BSMP app account. The password is not saved on this computer.", wraplength=360, justify="left", fg="#555").grid(row=1, column=0, columnspan=2, sticky="w", **pad)
    tk.Label(root, text="Email").grid(row=2, column=0, sticky="e", **pad)
    e_mail = tk.Entry(root, width=36)
    e_mail.grid(row=2, column=1, **pad)
    e_mail.insert(0, session.email)
    tk.Label(root, text="Password").grid(row=3, column=0, sticky="e", **pad)
    e_pass = tk.Entry(root, width=36, show="*")
    e_pass.grid(row=3, column=1, **pad)
    msg = tk.Label(root, text="", fg="#a32d2d", wraplength=360, justify="left")
    msg.grid(row=4, column=0, columnspan=2, sticky="w", **pad)

    def go(_=None):
        msg.config(text="Signing in...")
        root.update_idletasks()
        try:
            session.sign_in(e_mail.get().strip(), e_pass.get())
            done["ok"] = True
            root.destroy()
        except HttpError as e:
            text = "Incorrect email or password." if any(k in e.body for k in ("INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND", "INVALID_EMAIL")) else "Sign-in failed: " + e.body[:160]
            msg.config(text=text)
        except Exception as e:      # no internet etc.
            msg.config(text="Could not reach the sign-in service: %s" % e)

    tk.Button(root, text="Sign in", width=14, command=go).grid(row=5, column=1, sticky="e", padx=14, pady=(4, 14))
    root.bind("<Return>", go)
    (e_pass if session.email else e_mail).focus_set()
    root.mainloop()
    return done["ok"]


# ---------------------------------------------------------------- Firebase calls
def db_url(path, token):
    return "%s/%s.json?auth=%s" % (DB_URL, path, urllib.parse.quote(token, safe=""))


def storage_upload(token, storage_path, data):
    enc = urllib.parse.quote(storage_path, safe="")
    url = "https://firebasestorage.googleapis.com/v0/b/%s/o?uploadType=media&name=%s" % (BUCKET, enc)
    meta = json.loads(http("POST", url, data, {"Authorization": "Firebase " + token, "Content-Type": "application/dxf"}, timeout=300).decode("utf-8"))
    tok = (meta.get("downloadTokens") or "").split(",")[0]
    if not tok:
        meta = json.loads(http("GET", "https://firebasestorage.googleapis.com/v0/b/%s/o/%s" % (BUCKET, enc), None, {"Authorization": "Firebase " + token}).decode("utf-8"))
        tok = (meta.get("downloadTokens") or "").split(",")[0]
    if not tok:
        raise RuntimeError("upload worked but Firebase returned no download link")
    return "https://firebasestorage.googleapis.com/v0/b/%s/o/%s?alt=media&token=%s" % (BUCKET, enc, tok)


def clean_thickness(side):
    g = str(side.get("gauge") or "").strip()
    if g:
        return re.sub(r"\s*\(.*?\)\s*$", "", g).strip()        # "16 ga (.060)" -> "16 ga"
    try:
        t = float(side.get("thickness") or 0)
    except (TypeError, ValueError):
        t = 0
    return ("%.3f" % t).lstrip("0") if t > 0 else ""


def upload_file(session, path):
    name = os.path.basename(path)
    with open(path, "rb") as f:
        data = f.read()
    side = {}
    side_path = path + ".json"
    if os.path.exists(side_path):
        try:
            with open(side_path, "r", encoding="utf-8-sig") as f:
                side = json.load(f) or {}
        except Exception as e:
            log("  could not read %s: %s" % (os.path.basename(side_path), e))
    token = session.token()

    # a file of the same name that is still waiting (not cut yet) is updated in place, not added twice
    existing = http_json("GET", db_url("laser/files", token)) or {}
    old = {}
    for r in existing.values():
        if (isinstance(r, dict) and r.get("id") and r.get("status") in ("inbox", "queue") and not r.get("replacedBy")
                and str(r.get("name", "")).lower() == name.lower()):
            old = r
            break
    rec_id = old.get("id") or new_id()

    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
    storage_path = "laser/%s/%s" % (rec_id, safe)
    url = storage_upload(token, storage_path, data)

    part, rev = split_name(name)
    now = int(time.time() * 1000)
    # goes straight onto the To Cut list. Details the office already typed on a waiting file are kept
    # when the same file is saved again and SolidWorks sent nothing for that box.
    def pick(field, fresh):
        return str(fresh or old.get(field) or "").strip()
    rec = {
        "id": rec_id, "name": name,
        "customer": pick("customer", side.get("customer")),
        "part": pick("part", side.get("part")) or part,
        "rev": pick("rev", side.get("rev") or rev),
        "material": pick("material", side.get("material")),
        "thick": pick("thick", clean_thickness(side)),
        "qty": pick("qty", ""), "job": pick("job", ""), "note": pick("note", ""),
        "path": storage_path, "url": url, "size": len(data),
        "pv": False, "pvTodo": True, "status": "queue", "cuts": int(old.get("cuts") or 0),
        "queuedAt": now, "queuedBy": who(session.email),
        "createdAt": old.get("createdAt") or now, "by": who(session.email),
        "src": "solidworks" if side else "folder",
    }
    token = session.token()
    # one current file per customer + part: older ones step aside (same rule as the app)
    def key(s):
        return re.sub(r"\s+", " ", str(s or "").strip().lower())
    if key(rec["customer"]) and key(rec["part"]):
        for r in existing.values():
            if (isinstance(r, dict) and r.get("id") and r["id"] != rec_id and not r.get("replacedBy") and r.get("status") != "inbox"
                    and key(r.get("customer")) == key(rec["customer"]) and key(r.get("part")) == key(rec["part"])):
                http_json("PATCH", db_url("laser/files/" + r["id"], token), {"replacedBy": rec_id, "status": "done"})
    try:
        http("DELETE", db_url("laser/previews/" + rec_id, token))       # an old outline would no longer match
    except HttpError:
        pass
    http_json("PUT", db_url("laser/files/" + rec_id, token), rec)
    return rec


# ---------------------------------------------------------------- the folder loop
def explain(e):
    if isinstance(e, HttpError):
        if e.status in (401, 403) or "Permission denied" in e.body or "permission" in e.body.lower():
            return "Firebase refused it (%s). Are the 'laser' rules published, and is this account allowed? %s" % (e.status, e.body[:160])
        return str(e)
    return "%s: %s" % (type(e).__name__, e)


def move_done(path, folder):
    dest_dir = os.path.join(os.path.dirname(path), folder)
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, os.path.basename(path))
    try:
        if os.path.exists(dest):
            os.remove(dest)
        shutil.move(path, dest)
    except OSError as e:
        log("  could not move %s to %s: %s" % (os.path.basename(path), folder, e))
        return False
    try:
        if os.path.exists(path + ".json"):
            os.remove(path + ".json")
    except OSError:
        pass
    return True


def tidy_uploaded(folder):
    d = os.path.join(folder, "Uploaded")
    if not os.path.isdir(d):
        return
    cutoff = time.time() - KEEP_DAYS * 86400
    for n in os.listdir(d):
        p = os.path.join(d, n)
        try:
            if os.path.isfile(p) and os.path.getmtime(p) < cutoff:
                os.remove(p)
        except OSError:
            pass


def run(once=False):
    folder = watch_folder()
    os.makedirs(folder, exist_ok=True)
    os.makedirs(os.path.dirname(FOLDER_FILE), exist_ok=True)
    try:
        with open(FOLDER_FILE, "w", encoding="utf-8") as f:
            f.write(folder)
    except OSError:
        pass

    session = Session()
    if not session.auth.get("refresh"):
        if not ask_sign_in(session):
            log("Sign-in window closed. Not running.")
            return 1
    log("Laser Uploader running as %s. Watching %s" % (session.email, folder))
    tidy_uploaded(folder)

    seen = {}          # path -> (size, mtime) at the last look; a file is uploaded once it stops changing
    retry_at = {}      # path -> time of the next try after a failure
    last_tidy = time.time()
    while True:
        try:
            names = [n for n in os.listdir(folder) if n.lower().endswith(".dxf")]
        except OSError as e:
            log("Cannot read %s: %s" % (folder, e))
            names = []
        for n in names:
            p = os.path.join(folder, n)
            try:
                st = os.stat(p)
            except OSError:
                continue
            sig = (st.st_size, st.st_mtime)
            if seen.get(p) != sig or st.st_size == 0:
                seen[p] = sig          # new or still being written: look again next round
                if not once:
                    continue
            if time.time() < retry_at.get(p, 0):
                continue
            if st.st_size > MAX_BYTES:
                log("%s is over 25 MB - not uploaded (moved to 'Not uploaded')" % n)
                move_done(p, "Not uploaded")
                continue
            try:
                rec = upload_file(session, p)
                log("Uploaded %s  (part %s%s%s)" % (n, rec["part"], ", " + rec["customer"] if rec["customer"] else "", ", " + rec["thick"] if rec["thick"] else ""))
                seen.pop(p, None)
                if move_done(p, "Uploaded"):
                    retry_at.pop(p, None)
                else:
                    retry_at[p] = time.time() + 3600      # uploaded but stuck in the folder: do not send it again and again
            except NeedSignIn:
                if not ask_sign_in(session, "The saved sign-in stopped working (password changed?). Sign in again."):
                    log("Sign-in window closed. Stopping.")
                    return 1
            except PermissionError:
                pass                                       # SolidWorks still has the file open; next round
            except Exception as e:
                log("FAILED %s: %s" % (n, explain(e)))
                retry_at[p] = time.time() + 60
        if once:
            return 0
        if time.time() - last_tidy > 86400:
            tidy_uploaded(folder)
            last_tidy = time.time()
        time.sleep(POLL_SECONDS)


# ---------------------------------------------------------------- install / single instance
def pythonw():
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return exe if os.path.exists(exe) else sys.executable


def install():
    script = os.path.abspath(__file__)
    startup = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup")
    lnk = os.path.join(startup, "BSMP Laser Uploader.lnk")
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');$s.TargetPath='%s';$s.Arguments='\"%s\"';"
          "$s.WorkingDirectory='%s';$s.Description='Uploads DXF files from Documents\\Laser DXF to the BSMP Laser Files app';$s.Save()"
          % (lnk, pythonw(), script, os.path.dirname(script)))
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    folder = watch_folder()
    os.makedirs(folder, exist_ok=True)
    print("Startup shortcut created: " + lnk)
    print("Watch folder: " + folder)
    subprocess.Popen([pythonw(), script], cwd=os.path.dirname(script), close_fds=True,
                     creationflags=0x00000008 | 0x00000200)      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    print("Uploader started. A sign-in window opens the first time.")


def main():
    args = sys.argv[1:]
    if "--install" in args:
        install()
        return 0
    if "--signin" in args:
        try:
            os.remove(AUTH_FILE)
        except OSError:
            pass
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "BSMP_LaserUploader_Running")
    if ctypes.windll.kernel32.GetLastError() == 183:       # ERROR_ALREADY_EXISTS
        log("Already running - this copy exits.")
        return 0
    try:
        return run(once="--once" in args)
    except Exception as e:
        log("Stopped by an error: %s: %s" % (type(e).__name__, e))
        raise
    finally:
        ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    sys.exit(main())
