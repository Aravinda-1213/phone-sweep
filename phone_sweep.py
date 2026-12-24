"""Phone Sweep: see an Android phone's files by day in the browser, then upload, save or delete them."""
import hashlib, json, mimetypes, os, queue, re, secrets, shutil, struct, subprocess, sys, tempfile, threading, time
import urllib.request, webbrowser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shlex import quote

ROOT = "/sdcard"
WEB = Path(__file__).parent / "web"
SETTINGS = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "phone-sweep" / "settings.json"
TOKEN = secrets.token_urlsafe(16)  # in every URL, so no other web page can reach the delete endpoint
CHUNK = 2 * 1024 * 1024
FILES = {}
BUSY = set()  # ids that belong to a waiting or running job; nothing else may touch them
JOBS = []
WAITING = queue.Queue()
LOCK = threading.RLock()  # guards BUSY, JOBS and the settings file


def find_program(name, *places):
    """PATH first, then the folders where installers put it (PATH is stale until a new window opens)."""
    found = shutil.which(name)
    for place in places:
        found = found or next((str(p) for p in Path(os.environ.get("LOCALAPPDATA", "")).glob(place)), None)
    return found


ADB = find_program("adb", "Android/Sdk/platform-tools/adb.exe",
                   "Microsoft/WinGet/Packages/Google.PlatformTools*/platform-tools/adb.exe")
RCLONE = find_program("rclone", "Microsoft/WinGet/Links/rclone.exe",
                      "Microsoft/WinGet/Packages/Rclone.Rclone*/*/rclone.exe")
EXTENSIONS = {
    "Photos": "jpg jpeg png gif webp heic heif bmp dng",
    "Recorded videos": "mp4 mkv mov 3gp avi webm m4v",
    "Documents": "pdf doc docx xls xlsx ppt pptx txt csv epub",
    "Other files": "mp3 m4a aac opus ogg wav flac amr zip rar 7z apk xapk apks",
}
KIND = {ext: kind for kind, exts in EXTENSIONS.items() for ext in exts.split()}
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/heic", ".heic")


def shell(script):
    """Run a script on the phone. -d = the USB phone, never an emulator."""
    out = subprocess.run([ADB, "-d", "shell", "sh"], input=script.encode(), capture_output=True).stdout
    return out.decode("utf-8", "replace").replace("\r\n", "\n")  # adb on Windows sends CRLF


def read_phone(command):
    return subprocess.run([ADB, "-d", "exec-out", command], capture_output=True).stdout


def pull(path, dest):
    return subprocess.run([ADB, "-d", "pull", "-a", path, str(dest)], capture_output=True).returncode == 0


def file_day(name, mtime, kind):
    """Camera and WhatsApp put the date in the name; it survives copying, the modified time may not."""
    m = re.search(r"(?<!\d)(20\d\d)[-_]?(\d\d)[-_]?(\d\d)(?!\d)", name)
    if m and kind in ("Photos", "Recorded videos"):
        try:
            day = date(*map(int, m.groups()))
            if day <= date.today():
                return day.isoformat()
        except ValueError:
            pass
    return datetime.fromtimestamp(mtime).date().isoformat()


def scan():
    # App-private folders are skipped, except Android/media (WhatsApp). A name with a line break
    # is skipped too: it could be misread as a different file.
    out = shell(
        f"find {ROOT}/ \\( -path '{ROOT}/Android/data' -o -path '{ROOT}/Android/obb' -o -name .thumbnails \\) -prune"
        f" -o -type f ! -path '*\n*' -exec stat -c '%s %Y %n' {{}} + 2>/dev/null\n")
    FILES.clear()
    for line in out.split("\n"):
        m = re.fullmatch(r"(\d+) (\d+) (/.+)", line)
        if not m or "\ufffd" in line:
            continue
        size, mtime, path = int(m[1]), int(m[2]), m[3]
        name = path.rsplit("/", 1)[1]
        kind = KIND.get(name.rsplit(".", 1)[-1].lower())
        if not kind:
            continue
        day = file_day(name, mtime, kind)
        if kind == "Recorded videos" and not re.search(r"/dcim/|screen ?record", path.lower()):
            kind = "Downloaded videos"
        i = len(FILES)
        FILES[i] = dict(id=i, name=name, path=path, size=size, mtime=mtime, day=day, kind=kind, saved="", error="")


def storage():
    """Total and free bytes on the phone; None if it does not answer."""
    m = re.search(r"\s(\d+)\s+(\d+)\s+(\d+)\s+\d+%", shell(f"df -k {ROOT}/"))
    return {"total": int(m[1]) * 1024, "free": int(m[3]) * 1024} if m else None


def find_duplicates():
    """Groups of ids with identical content; the first of each group is the one to keep."""
    by_size = defaultdict(list)
    for f in list(FILES.values()):
        if f["size"] >= 50 * 1024 and f["id"] not in BUSY:
            by_size[f["size"]].append(f)
    script = "".join(f"echo {f['id']} $(md5sum < {quote(f['path'])})\n"
                     for group in by_size.values() if len(group) > 1 for f in group)
    by_hash = defaultdict(list)
    for m in re.finditer(r"^(\d+) ([0-9a-f]{32})\b", shell(script), re.M):
        f = FILES.get(int(m[1]))
        if f:
            by_hash[f["size"], m[2]].append(f)

    def rank(f):
        p = f["path"].lower()
        place = 3 if "whatsapp" in p else 2 if "/download" in p else 0 if "/dcim/" in p else 1
        return place, f["mtime"]
    groups = [sorted(g, key=rank) for g in by_hash.values() if len(g) > 1]
    groups.sort(key=lambda g: -g[0]["size"] * (len(g) - 1))
    return [[f["id"] for f in g] for g in groups]


def delete(ids, only_unchanged=False):
    """Returns the ids the phone confirms are gone. only_unchanged: leave files edited since the scan."""
    def check(f, p):
        return f"[ \"$(stat -c '%s %Y' {p})\" = '{f['size']} {f['mtime']}' ] && " if only_unchanged else ""
    script = "".join(f"{check(FILES[i], p)}rm -f -- {p}; [ -e {p} ] || echo {i}\n"
                     for i in ids for p in [quote(FILES[i]["path"])])
    gone = [int(line) for line in shell(script).split()]
    with LOCK:
        for i in gone:
            FILES.pop(i, None)
    return gone


def thumbnail(path):
    """The small preview cameras embed in a JPEG, with its rotation; None if there is none."""
    head = read_phone(f"head -c 131072 {quote(path)} 2>/dev/null")
    start = head.find(b"\xff\xd8\xff", 2)
    end = head.find(b"\xff\xd9", start)
    if start < 0 or end - start < 1000:
        return None
    turn = re.search(rb"\x12\x01\x03\x00\x01\x00\x00\x00([\x01-\x08])|\x01\x12\x00\x03\x00\x00\x00\x01\x00([\x01-\x08])", head[:start])
    exif = b"Exif\0\0II*\0\x08\0\0\0\x01\0\x12\x01\x03\0\x01\0\0\0" + ((turn[1] or turn[2]) if turn else b"\x01") + b"\0" * 7
    return b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + head[start + 2:end + 2]


class SweepError(Exception):
    """A problem to show to the user."""


def load_settings():
    try:
        return json.loads(SETTINGS.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(**changes):
    with LOCK:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps(load_settings() | changes), "utf-8")


def rclone(*args, timeout=90):
    if not RCLONE:
        raise SweepError("rclone is missing. Double-click '1 - Setup.bat', then start Phone Sweep again.")
    try:
        done = subprocess.run([RCLONE, *args], capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise SweepError("This took too long. Check the internet connection and try again.")
    if done.returncode:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines() or ["Unknown rclone error"]
        raise SweepError(lines[-1][-400:])
    return done.stdout.decode("utf-8")


def drives():
    return [line.rstrip(":") for line in rclone("listremotes").splitlines()]


def saved_logins():
    return json.loads(rclone("config", "dump"))


def google_client():
    """The Google client ID of a drive already set up on this laptop, to reuse for new logins."""
    return next((d for d in saved_logins().values() if d.get("type") == "drive" and d.get("client_id")), None)


def account_email(name):
    """The Google account behind a login. Empty if unknown; only used as a label."""
    try:
        token = json.loads(saved_logins()[name]["token"])["access_token"]
        request = urllib.request.Request("https://www.googleapis.com/drive/v3/about?fields=user(emailAddress)",
                                         headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(request, timeout=10) as reply:
            return json.load(reply)["user"]["emailAddress"]
    except (OSError, ValueError, KeyError):
        return ""


def drive_path(req, *more):
    if req["drive"] not in drives():
        raise SweepError("Unknown drive")
    return req["drive"] + ":" + "/".join([*req["path"], *more])


def login(name, client_id="", client_secret=""):
    """Google sign-in opens in the browser; rclone keeps the login on this laptop."""
    if name in drives():
        rclone("config", "reconnect", name + ":", "--auto-confirm", timeout=300)
        return
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", name):
        raise SweepError("Use only letters, numbers, - and _ in the name.")
    if not client_id:
        # rclone's shared Google client is being retired, so one of the user's own is needed.
        own = google_client()
        if not own:
            raise SweepError("Enter your Google client ID and secret. The README shows how to get them.")
        client_id, client_secret = own["client_id"], own.get("client_secret", "")
    try:
        rclone("config", "create", name, "drive", "scope=drive", "client_id=" + client_id,
               "client_secret=" + client_secret, timeout=300)
    except SweepError:
        if name in drives():
            rclone("config", "delete", name)  # do not leave a half-made login behind
        raise


class DriveFolder:
    def __init__(self, target):
        self.target = target

    def clean(self, name):
        return name

    def listing(self, sizes):
        return [(item["Name"].lower(), item.get("Hashes", {}).get("md5", "")) for item in
                json.loads(rclone("lsjson", self.target, "--files-only", "--hash", "--hash-type", "MD5", timeout=300))]

    def put(self, local, name):
        rclone("copyto", str(local), f"{self.target}/{name}", "--no-check-dest", timeout=None)


class LaptopFolder:
    def __init__(self, folder):
        self.folder = Path(folder)

    def clean(self, name):
        return re.sub(r'[<>:"/\\|?*]', "_", name).rstrip(". ") or "file"

    def listing(self, sizes):
        """Only files the size of one we are saving can be the same file, so only those are read."""
        return [(p.name.lower(), file_md5(p) if p.stat().st_size in sizes else "")
                for p in self.folder.iterdir() if p.is_file()]

    def put(self, local, name):
        part = self.folder / f"{name}.{secrets.token_hex(4)}.part"
        try:
            shutil.move(local, part)
            part.rename(self.folder / name)  # on Windows this fails rather than overwrite
        finally:
            part.unlink(missing_ok=True)


def file_md5(path):
    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "md5").hexdigest()


def explain(error):
    text = str(error)
    if "storageQuotaExceeded" in text:
        return "Google Drive is full"
    if getattr(error, "winerror", None) == 112 or getattr(error, "errno", None) == 28:
        return "the laptop's disk is full"
    return text


def add_job(ids, place, kind, label, remove):
    """Queue files for saving. A file already in another job is left to that job."""
    with LOCK:
        files = [FILES[i] for i in ids if i in FILES and i not in BUSY]
        if not files:
            raise SweepError("Those files are already in the queue.")
        BUSY.update(f["id"] for f in files)
        job = dict(id=len(JOBS), kind=kind, label=label, remove=remove, state="waiting", total=len(files),
                   bytes=sum(f["size"] for f in files), done=0, done_bytes=0, saved=0, deleted=0, failed=[],
                   error="", files=files, place=place)
        JOBS.append(job)
    WAITING.put(job)


def stop_job(job):
    """Files being copied right now are finished; the rest stay on the phone."""
    with LOCK:
        if job["state"] == "waiting":
            job["state"] = "stopped"
            BUSY.difference_update(f["id"] for f in job["files"])
        elif job["state"] == "running":
            job["state"] = "stopping"


def work():
    while True:
        job = WAITING.get()
        with LOCK:
            if job["state"] != "waiting":
                continue
            job["state"] = "running"
        try:
            run_job(job)
        except Exception as e:  # the queue must survive any one job
            job["error"] = explain(e)
        with LOCK:
            BUSY.difference_update(f["id"] for f in job["files"])
            job["state"] = "stopped" if job["state"] == "stopping" else "done"


def run_job(job):
    """Copy files to the job's folder, never overwriting. A file counts as saved, and is deleted from the
    phone if asked, only when a fresh look at the folder shows it there with the phone's own checksum."""
    lock = threading.Lock()
    place, sizes = job["place"], {f["size"] for f in job["files"]}
    taken, sent = dict(place.listing(sizes)), {}

    def fail(f, error):
        f["error"] = error
        job["failed"].append({"name": f["name"], "error": error})

    def one(f):
        if job["state"] == "stopping":
            return
        local = Path(TEMP.name) / f"job-{f['id']}"
        try:
            if not pull(f["path"], local) or local.stat().st_size != f["size"]:
                raise SweepError("could not read it from the phone")
            md5 = file_md5(local)
            if shell(f"md5sum < {quote(f['path'])}")[:32] != md5:
                raise SweepError("the copy did not match the phone")
            clean = place.clean(f["name"])
            stem, ext = os.path.splitext(clean)
            name, n = clean, 1
            with lock:
                while name.lower() in taken and taken[name.lower()] != md5:
                    n += 1
                    name = f"{stem} ({n}){ext}"
                present = name.lower() in taken
                taken[name.lower()] = md5
            if not present:
                try:
                    place.put(local, name)
                except Exception:
                    with lock:
                        del taken[name.lower()]
                    raise
            with lock:
                sent[f["id"]] = (name.lower(), md5)
                job["done"] += 1
                job["done_bytes"] += f["size"]
        except Exception as e:  # any one file may fail; it must be reported as not saved
            with lock:
                fail(f, explain(e))
        finally:
            local.unlink(missing_ok=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, job["files"]))
    there = set(place.listing(sizes)) if sent else set()
    saved = []
    for f in job["files"]:
        if f["id"] in sent:
            if sent[f["id"]] in there:
                f["saved"], f["error"] = job["kind"], ""
                saved.append(f["id"])
            else:
                fail(f, "could not confirm it was saved")
    job["saved"] = len(saved)
    if job["remove"]:
        job["deleted"] = len(delete(saved, only_unchanged=True))


def pick_folder(start):
    """The normal Windows folder window, in its own process because tkinter needs a main thread."""
    code = ("import sys, tkinter as t; from tkinter import filedialog as d; r = t.Tk(); r.withdraw();"
            "r.attributes('-topmost', True);"
            "sys.stdout.buffer.write(d.askdirectory(parent=r, initialdir=sys.argv[1], title='Save to').encode())")
    return subprocess.run([sys.executable, "-c", code, start], capture_output=True).stdout.decode()


def laptop_folder():
    return load_settings().get("laptop") or str(Path.home() / "Pictures" / "From phone")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, ctype="application/json", status=200, **headers):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        headers = {"Content-Type": ctype, "Content-Length": len(body), "X-Content-Type-Options": "nosniff",
                   "Referrer-Policy": "no-referrer",
                   "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'", **headers}
        for k, v in headers.items():
            self.send_header(k.replace("_", "-"), str(v))
        self.end_headers()
        try:
            self.wfile.write(body)
        except ConnectionError:
            pass  # browser moved on

    def route(self):
        parts = self.path.split("?")[0].strip("/").split("/")
        if not secrets.compare_digest(parts[0].encode(), TOKEN.encode()):
            return None, None
        f = FILES.get(int(parts[2])) if len(parts) == 3 and parts[2].isdigit() else None
        return (parts[1] if len(parts) > 1 else ""), f

    def answer(self, work):
        try:
            self.reply({"ok": work()})
        except SweepError as e:
            self.reply({"error": str(e), "login": bool(re.search(r"invalid_grant|token|unauthorized", str(e), re.I))})

    def do_GET(self):
        action, f = self.route()
        if action in ("", "style.css", "app.js"):
            page = WEB / (action or "index.html")
            return self.reply(page.read_bytes(), mimetypes.types_map[page.suffix] + "; charset=utf-8", Cache_Control="no-store")
        if action == "list":
            with LOCK:
                files = [{k: v for k, v in f.items() if k != "mtime"} | {"busy": f["id"] in BUSY} for f in FILES.values()]
            return self.reply({"files": files, "storage": storage()})
        if action == "jobs":
            with LOCK:
                return self.reply([{k: v for k, v in job.items() if k not in ("files", "place")} for job in JOBS])
        if action == "drives":
            return self.answer(lambda: {"names": drives(), "client": bool(google_client()), **load_settings()})
        if action == "laptop":
            return self.reply({"ok": {"folder": laptop_folder(), "remove": load_settings().get("remove", False)}})
        if action == "duplicates":
            return self.reply(find_duplicates())
        if action not in ("file", "thumb") or not f or f["kind"] in ("Documents", "Other files"):
            return self.reply({}, status=404)
        ctype = mimetypes.guess_type(f["name"])[0] or "application/octet-stream"
        path = quote(f["path"])
        span = re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if span or "ideo" in f["kind"]:
            start = int(span[1]) if span else 0
            end = min(f["size"], start + CHUNK, int(span[2]) + 1 if span and span[2] else f["size"])
            if start >= end:
                return self.reply(b"", status=416, Content_Range=f"bytes */{f['size']}")
            skip = start // CHUNK
            data = read_phone(f"dd if={path} bs={CHUNK} skip={skip} count=2 2>/dev/null")
            data = data[start - skip * CHUNK:end - skip * CHUNK]
            if not data:
                return self.reply({}, status=404)
            return self.reply(data, ctype, 206, Accept_Ranges="bytes",
                              Content_Range=f"bytes {start}-{start + len(data) - 1}/{f['size']}")
        data = None
        if action == "thumb" and ctype == "image/jpeg":
            data = thumbnail(f["path"])
        data = data or read_phone(f"cat {path} 2>/dev/null")
        self.reply(data, ctype, 200 if data else 404, Cache_Control="private, max-age=86400")

    def new_folder(self, req):
        name = req["name"].strip()
        if not name or name in (".", "..") or re.search(r"[/\\]", name):
            raise SweepError("That folder name cannot be used. Leave out / and \\.")
        rclone("mkdir", drive_path(req, name))
        return name

    def new_job(self, req):
        remove = req["remove"] is True
        if req["kind"] == "drive":
            add_job(req["ids"], DriveFolder(drive_path(req)), "drive", " / ".join([req["drive"], *req["path"]]), remove)
            save_settings(drive=req["drive"], path=req["path"], remove=remove)
        else:
            folder = laptop_folder()
            try:
                Path(folder).mkdir(parents=True, exist_ok=True)
            except OSError as e:
                raise SweepError(f"Cannot use that folder: {e}")
            add_job(req["ids"], LaptopFolder(folder), "laptop", folder, remove)
            save_settings(laptop=folder, remove=remove)

    def choose_folder(self):
        folder = pick_folder(laptop_folder())
        if folder:
            save_settings(laptop=str(Path(folder)))
        return laptop_folder()

    def delete_now(self, ids):
        with LOCK:
            ids = [i for i in ids if i in FILES and i not in BUSY]
            BUSY.update(ids)
        try:
            return delete(ids)
        finally:
            with LOCK:
                BUSY.difference_update(ids)

    def do_POST(self):
        action, f = self.route()
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "null")
        if action == "delete":
            return self.reply({"ok": self.delete_now(req)})
        if action == "login":
            return self.answer(lambda: login(req["name"], req.get("id", ""), req.get("secret", "")))
        if action == "folders":
            return self.answer(lambda: sorted({d["Name"] for d in json.loads(rclone(
                "lsjson", drive_path(req), "--dirs-only", "--no-modtime", "--retries", "1"))}, key=str.lower))
        if action == "mkdir":
            return self.answer(lambda: self.new_folder(req))
        if action == "email":
            return self.answer(lambda: account_email(req["name"]))
        if action == "jobs":
            return self.answer(lambda: self.new_job(req))
        if action == "stop":
            return self.answer(lambda: stop_job(JOBS[int(req["id"])]))
        if action == "choose-folder":
            return self.answer(self.choose_folder)
        if action == "open" and f:
            dest = Path(TEMP.name) / (str(f["id"]) + os.path.splitext(f["name"])[1])
            try:
                if not dest.exists() and not pull(f["path"], dest):
                    raise OSError("could not copy it from the phone")
                os.startfile(dest)
                return self.reply({"ok": True})
            except OSError as e:
                return self.reply({"error": f"Could not open it: {e}"})
        self.reply({}, status=404)


def main():
    if not ADB:
        sys.exit("A program called adb is missing. Double-click '1 - Setup.bat' first, then try again.")
    if subprocess.run([ADB, "-d", "get-state"], capture_output=True).returncode:
        print("Waiting for the phone. Connect it by USB with USB debugging on, unlock it, and tap Allow on its screen.")
        while subprocess.run([ADB, "-d", "get-state"], capture_output=True).returncode:
            time.sleep(2)
    print("Reading the phone's file list ...")
    scan()
    if not FILES:
        sys.exit("No files found. Unlock the phone, reconnect the cable and try again.")
    threading.Thread(target=work, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{server.server_port}/{TOKEN}/"
    print(f"{len(FILES)} files found. Opening {url}\nKeep this window open. Close it when finished.")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


TEMP = tempfile.TemporaryDirectory(prefix="phone-sweep-", ignore_cleanup_errors=True)
if __name__ == "__main__":
    main()
