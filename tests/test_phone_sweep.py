"""Self-check on a fake phone folder, using bash in place of adb: python tests/test_phone_sweep.py"""
import json, os, shutil, struct, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import phone_sweep as g

BASH = shutil.which("bash", path=os.environ.get("GIT_BASH", r"C:\Program Files\Git\bin")) or shutil.which("bash")  # Git Bash, not WSL
tmp = tempfile.TemporaryDirectory()
sd = Path(tmp.name) / "sd"
g.ROOT = subprocess.run([BASH, "-c", 'cygpath -u "$1"', "_", str(sd)], capture_output=True, text=True).stdout.strip()
with mock.patch("subprocess.run", return_value=mock.Mock(stdout=b"1 2 /a.jpg\r\n")):
    assert g.shell("") == "1 2 /a.jpg\n"
g.shell = lambda s: subprocess.run([BASH], input=s.encode(), capture_output=True).stdout.decode()
g.read_phone = lambda c: subprocess.run([BASH, "-c", c], capture_output=True).stdout

g.pull = lambda path, dest: bool(shutil.copy2(str(sd) + path.removeprefix(g.ROOT), dest))
# "fake" stands in for Google Drive: an rclone drive that is a local folder. The real config is not touched.
cloud = Path(tmp.name) / "cloud"
(cloud / "trip copy/trips").mkdir(parents=True)
conf = Path(tmp.name) / "rclone.conf"
conf.write_text(f"[fake]\ntype = alias\nremote = {cloud.as_posix()}\n")
os.environ["RCLONE_CONFIG"] = str(conf)
g.SETTINGS = Path(tmp.name) / "settings.json"


def put(rel, data, mtime=1672900000):  # 2023-01-05
    p = sd / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    os.utime(p, (mtime, mtime))
    return p


wa = "Android/media/com.whatsapp/WhatsApp/Media/"
photo, video = os.urandom(60000), os.urandom(5_000_000)
keep = put("DCIM/Camera/IMG_20220310_101010 it's $(x).jpg", photo)
copy = put(wa + "WhatsApp Images/copy ü.jpg", photo)
put("DCIM/Camera/VID_20230105_1.mp4", video)
put("Download/film.mp4", b"v")
put("Download/bill 2019-01-01.pdf", b"d")
put("Download/unknown.xyz", b"?")
private = put("Android/data/app/a.jpg", photo)
small = b"\xff\xd8\xff" + b"t" * 2000 + b"\xff\xd9"
put("DCIM/Camera/thumb.jpg", b"\xff\xd8\xff\xe1" + b"\x12\x01\x03\x00\x01\x00\x00\x00\x06\x00" + small + b"rest" * 9000)

g.scan()
by = {f["name"]: f for f in g.FILES.values()}
assert len(by) == 6, by.keys()
assert (by[keep.name]["day"], by[keep.name]["kind"]) == ("2022-03-10", "Photos")
assert by["VID_20230105_1.mp4"]["kind"] == "Recorded videos" and by["film.mp4"]["kind"] == "Downloaded videos"
assert by["bill 2019-01-01.pdf"]["day"] == "2023-01-05"  # date in a document name is not its download date
assert g.file_day("IMG_20231399.jpg", 1672900000, "Photos") == "2023-01-05"

server = g.ThreadingHTTPServer(("127.0.0.1", 0), g.Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
root = f"http://127.0.0.1:{server.server_port}/"


def get(path, data=None, token=g.TOKEN, **headers):
    return urllib.request.urlopen(urllib.request.Request(f"{root}{token}/{path}", data, headers))


vid = by["VID_20230105_1.mp4"]["id"]
r = get(f"file/{vid}", Range="bytes=2097000-")
assert r.status == 206 and r.read() == video[2097000:2097000 + g.CHUNK]
assert get(f"file/{vid}", Range="bytes=4999990-").read() == video[-10:]
assert get(f"file/{by[keep.name]['id']}").read() == photo
thumb = get(f"thumb/{by['thumb.jpg']['id']}").read()
n = struct.unpack(">H", thumb[4:6])[0]
assert thumb[:4] == b"\xff\xd8\xff\xe1" and thumb[4 + n:] == small[2:] and thumb[30] == 6

ids = [by[keep.name]["id"], by[copy.name]["id"]]
assert json.load(get("duplicates")) == [ids]
try:
    get("delete", json.dumps(ids).encode(), token="wrong")
    raise AssertionError("deleted without the token")
except urllib.error.HTTPError as e:
    assert e.code == 404
assert keep.exists() and copy.exists()
assert json.load(get("delete", json.dumps([ids[1], 9999]).encode())) == {"ok": [ids[1]]}
assert keep.exists() and private.exists() and not copy.exists()


def post(action, **body):
    return json.load(get(action, json.dumps(body).encode()))


def run(ids, path=None, remove=True):
    """Queue files for the fake drive (or the laptop folder), wait, and return the finished job."""
    target = dict(kind="drive", drive="fake", path=path) if path is not None else dict(kind="laptop")
    res = post("jobs", ids=ids, remove=remove, **target)
    assert "error" not in res, res
    return finish()


def finish():
    while True:
        jobs = json.load(get("jobs"))
        if all(j["state"] in ("done", "stopped") for j in jobs):
            assert not g.BUSY and not list(Path(g.TEMP.name).iterdir())
            return jobs[-1]
        time.sleep(0.05)


def name_id(name):
    return next(f["id"] for f in g.FILES.values() if f["name"] == name)


threading.Thread(target=g.work, daemon=True).start()
trips = ["trip copy", "trips"]
assert json.load(get("drives"))["ok"]["names"] == ["fake"]
assert post("folders", drive="fake", path=["trip copy"])["ok"] == ["trips"]
assert "error" in post("folders", drive="other", path=[])
assert "error" in post("mkdir", drive="fake", path=trips, name="a/b")
assert post("mkdir", drive="fake", path=trips, name=" Goa & Ooty 2023 ")["ok"] == "Goa & Ooty 2023"
goa = cloud / "trip copy/trips/Goa & Ooty 2023"
goa_path = trips + [goa.name]
(goa / "film.mp4").write_bytes(b"different")  # same name, other content: must survive
film, photo_id = by["film.mp4"]["id"], ids[0]

# Upload only: everything stays on the phone
job = run([film, photo_id], goa_path, remove=False)
assert (job["saved"], job["deleted"]) == (2, 0) and keep.exists() and g.FILES[film]["saved"] == "drive"
assert (goa / "film.mp4").read_bytes() == b"different" and (goa / "film (2).mp4").read_bytes() == b"v"
assert (goa / keep.name).read_bytes() == photo

# Upload and delete: already in Drive, so no second copy, but gone from the phone
job = run([film, photo_id], goa_path)
assert (job["saved"], job["deleted"], job["failed"]) == (2, 2, []) and len(list(goa.iterdir())) == 3
assert not keep.exists() and not (sd / "Download/film.mp4").exists() and film not in g.FILES
assert private.exists() and (sd / "Download/bill 2019-01-01.pdf").exists()

# Laptop: same rules
laptop = Path(tmp.name) / "laptop"
laptop.mkdir()
g.save_settings(laptop=str(laptop))
(laptop / "film.mp4").write_bytes(b"w")  # same name and size, other content
put("Download/film.mp4", b"v")
g.scan()
job = run([name_id("film.mp4"), vid2 := name_id("VID_20230105_1.mp4")], remove=False)
assert (job["saved"], job["deleted"]) == (2, 0)
assert (laptop / "film.mp4").read_bytes() == b"w" and (laptop / "film (2).mp4").read_bytes() == b"v"
assert (laptop / "VID_20230105_1.mp4").read_bytes() == video
job = run([name_id("film.mp4")])
assert job["deleted"] == 1 and len(list(laptop.iterdir())) == 3 and not (sd / "Download/film.mp4").exists()
assert g.LaptopFolder(laptop).clean('a:b?.jpg') == "a_b_.jpg"

# Must stay on the phone: upload failed, upload only claims success, copy differs from the phone, edited since the scan
bill = sd / "Download/bill 2019-01-01.pdf"
real, real_pull = g.rclone, g.pull


def broken(*a, **k):
    if a[0] == "copyto":
        raise g.SweepError("storageQuotaExceeded")
    return real(*a, **k)


for fake in (broken, lambda *a, **k: "" if a[0] == "copyto" else real(*a, **k)):
    g.rclone = fake
    job = run([name_id(bill.name)], trips)
    assert (job["saved"], job["deleted"], len(job["failed"])) == (0, 0, 1) and bill.exists(), job
g.rclone = real
g.pull = lambda path, dest: bool(Path(dest).write_bytes(b"X"))
job = run([name_id(bill.name)], trips)
assert "did not match" in job["failed"][0]["error"] and bill.exists()
g.pull = real_pull
os.utime(bill, (1672900099, 1672900099))
job = run([name_id(bill.name)], trips)
assert (job["saved"], job["deleted"]) == (1, 0) and bill.exists()
job = run([name_id(bill.name)], ["no such folder"])
assert job["error"] and not job["deleted"] and bill.exists()

# Queue: a queued file cannot be deleted or queued twice; a set removed from the queue is left alone
gate = threading.Event()
g.pull = lambda *a: gate.wait(20) and real_pull(*a)
thumb_id, bill_id = name_id("thumb.jpg"), name_id(bill.name)
assert "error" not in post("jobs", ids=[vid2], remove=True, kind="drive", drive="fake", path=trips)
assert "error" not in post("jobs", ids=[vid2, bill_id], remove=True, kind="drive", drive="fake", path=trips)
second = json.load(get("jobs"))[-1]
assert second["total"] == 1 and "error" in post("jobs", ids=[vid2], remove=False, kind="laptop")
assert json.load(get("delete", json.dumps([vid2, bill_id, thumb_id]).encode())) == {"ok": [thumb_id]}
post("stop", id=second["id"])
gate.set()
assert finish()["state"] == "stopped" and bill.exists() and (cloud / "trip copy/trips/VID_20230105_1.mp4").exists()
assert not (sd / "DCIM/Camera/VID_20230105_1.mp4").exists()
print("PASS")
