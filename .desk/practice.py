"""Runs the practice cloud: starts it, rebuilds it, and keeps track of what is inside.

The practice cloud is Moto, a free copy of Amazon's cloud that runs on this computer.
It forgets everything when it stops. So this file remembers which version of office.tf
was applied last, and builds it again.

  python3 .desk/practice.py wake      runs by itself when the codespace starts: the cloud first, then what was in it
  python3 .desk/practice.py desk      runs by itself when the codespace opens in the browser: starts the Desk
  python3 .desk/practice.py up        start everything, and wait until it's done
  python3 .desk/practice.py rebuild   build the practice cloud again from the last file you applied
"""
import base64
import fcntl
import functools
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KEEP = os.path.join(ROOT, ".practice")
CLOUD = os.environ.get("PRACTICE_CLOUD", "http://localhost:5000")
DESK = "http://localhost:" + os.environ.get("DESK_PORT", "8080")
REBUILD = "Rebuilding the practice cloud"
PLACES = {
    "us-east-2": "Ohio", "us-west-2": "Oregon", "us-east-1": "Virginia", "us-west-1": "California",
    "ca-central-1": "Montreal", "ca-west-1": "Calgary",
}
# What happens on which day. Packed so nobody reads the ending by accident.
STORY = json.loads(zlib.decompress(base64.b64decode(open(os.path.join(HERE, "story.dat")).read())))


@functools.lru_cache(maxsize=None)
def client(kind, place="us-east-2"):
    import boto3
    from botocore.config import Config
    return boto3.client(kind, endpoint_url=CLOUD, region_name=place, aws_access_key_id="practice",
                        aws_secret_access_key="practice",
                        config=Config(retries={"max_attempts": 1}, connect_timeout=2, read_timeout=10,
                                      s3={"addressing_style": "path"}))


# ------------------------------------------------------------------ what we remember
def load():
    try:
        with open(os.path.join(KEEP, "world.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"day": 1, "drives": {}, "staff": {}, "copies": {}, "shop": {}, "events": []}


def save(w):
    os.makedirs(KEEP, exist_ok=True)
    tmp = os.path.join(KEEP, "world.tmp")
    with open(tmp, "w") as f:
        json.dump(w, f, indent=1)
    os.replace(tmp, os.path.join(KEEP, "world.json"))


class Lock:
    """Only one of rebuild, watch or a button changes the practice cloud at a time."""
    name = "lock"

    def __init__(self, wait=None):
        self.wait = wait

    def __enter__(self):
        os.makedirs(KEEP, exist_ok=True)
        self.f = open(os.path.join(KEEP, self.name), "w")
        end = time.time() + (self.wait or 0)
        while True:
            try:
                fcntl.flock(self.f, fcntl.LOCK_EX | (0 if self.wait is None else fcntl.LOCK_NB))
                return self
            except BlockingIOError:
                if time.time() > end:
                    self.f.close()
                    raise TimeoutError(self.name)
                time.sleep(0.1)

    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


class Working(Lock):
    """Held from start to end by the one process that starts or rebuilds the cloud. If that process dies, the lock opens by itself."""
    name = "working"


def working():
    try:
        with Working(0):
            return False
    except TimeoutError:
        return True


# ------------------------------------------------------------------ is the cloud there?
def alive():
    try:
        urllib.request.urlopen(CLOUD + "/moto-api/", timeout=2).read(10)
        return True
    except Exception:
        return False


def start_cloud(wait=240):
    """Waits until the practice cloud answers. After a stop the disk is slow, and then this can take more than a minute.
    If its program ends too early, it starts it again."""
    if alive():
        return
    os.makedirs(KEEP, exist_ok=True)
    log = open(os.path.join(KEEP, "cloud.log"), "ab")
    moto, end = None, time.time() + wait
    while time.time() < end:
        if moto is None or moto.poll() is not None:
            if moto:
                time.sleep(3)
                if alive():
                    return
            moto = subprocess.Popen(["moto_server", "-H", "127.0.0.1", "-p", "5000"], stdout=log, stderr=log,
                                    stdin=subprocess.DEVNULL, start_new_session=True)
        time.sleep(0.5)
        if alive():
            return
    raise SystemExit("The practice cloud did not start. Look in .practice/cloud.log")


def wipe_cloud():
    req = urllib.request.Request(CLOUD + "/moto-api/reset", method="POST")
    urllib.request.urlopen(req, timeout=60).read()


# The practice cloud forgets everything when it stops. So a cloud that is finished gets a name, kept inside the cloud itself
# and in world.json. When the two are different, this is a new cloud, and what isn't in it has to be built, not counted as lost.
NAME = "practice-cloud-number-"


def sign_cloud():
    number = str(time.time_ns())
    client("s3").create_bucket(Bucket=NAME + number, CreateBucketConfiguration={"LocationConstraint": "us-east-2"})
    return number


def finished(w, seen):
    return bool(seen["cloud"]) and seen["cloud"] == w.get("cloud")


def applied():
    """The files that were applied last, one for each folder."""
    return glob.glob(os.path.join(KEEP, "applied", "*.tf"))


# ------------------------------------------------------------------ look inside
def who_can_enter(group):
    """Which addresses a door lets in."""
    out = []
    for p in group.get("IpPermissions", []):
        kind = str(p.get("IpProtocol"))
        every = kind == "-1"
        for who in [r["CidrIp"] for r in p.get("IpRanges", [])] + [r["CidrIpv6"] for r in p.get("Ipv6Ranges", [])]:
            out.append({"from": 0 if every else p.get("FromPort") if kind == "tcp" else -1, "to": 65535 if every else p.get("ToPort") if kind == "tcp" else -1, "who": who})
    return out


def staff_of(text):
    m = re.search(r"open-patient-files-for(.*)", text or "")
    return m.group(1).split() if m else []


def look():
    """Everything that exists in the practice cloud right now, read from the cloud itself."""
    offices, shop = {}, None
    s3 = client("s3")
    buckets = {}
    for b in s3.list_buckets().get("Buckets", []):
        n = b["Name"]
        place = s3.get_bucket_location(Bucket=n).get("LocationConstraint") or "us-east-1"
        buckets[n] = {"place": place, "things": len(s3.list_objects_v2(Bucket=n).get("Contents", []))}
    for place in PLACES:
        ec2 = client("ec2", place)
        groups = ec2.describe_security_groups()["SecurityGroups"]
        mine = [g for g in groups if g["GroupName"] != "default"]
        servers = [i for r in ec2.describe_instances()["Reservations"] for i in r["Instances"]
                   if i["State"]["Name"] in ("running", "pending", "stopped")]
        if not mine and not servers:
            continue
        tag = lambda x, k: next((t["Value"] for t in x.get("Tags", []) if t["Key"] == k), None)
        nets = {tag(v, "Office"): v for v in ec2.describe_vpcs()["Vpcs"] if tag(v, "Office")}
        drives = {tag(v, "Office"): v for v in ec2.describe_volumes()["Volumes"] if tag(v, "Office")}
        for g in mine:
            if g["GroupName"] == "two-tulips-front-door":
                shop = shop or {"sign": None, "photos": None}
                shop["door"] = who_can_enter(g)
        for i in servers:
            office = tag(i, "Office")
            if not office:
                shop = shop or {"door": []}
                shop["sign"] = tag(i, "Name")
                continue
            raw = ec2.describe_instance_attribute(InstanceId=i["InstanceId"], Attribute="userData")
            text = base64.b64decode(raw.get("UserData", {}).get("Value", "") or b"").decode("utf8", "replace")
            o = offices.setdefault(office, {"key": office})
            o.update(sign=tag(i, "Name"), place=place, server=i["InstanceId"], staff=staff_of(text),
                     server_text=text)
        for office, v in nets.items():
            o = offices.setdefault(office, {"key": office, "sign": tag(v, "Name"), "place": place})
            o["network"] = v["CidrBlock"]
            for g in mine:
                if g["VpcId"] == v["VpcId"]:
                    if g["GroupName"].endswith("booking-door"):
                        o["booking_door"] = who_can_enter(g)
                    if g["GroupName"].endswith("files-door"):
                        o["files_door"] = who_can_enter(g)
        for office, v in drives.items():
            if office in offices:
                offices[office]["drive"] = v["VolumeId"]
                offices[office]["cable"] = any(a["InstanceId"] == offices[office].get("server")
                                               for a in v.get("Attachments", []))
    for o in offices.values():
        b = buckets.get(f"teacup-{o['key']}-night-copies")
        if b:
            o["copies_place"] = b["place"]
    photos = [(n, b) for n, b in buckets.items() if n.startswith("two-tulips")]
    if photos:
        shop = shop or {"door": [], "sign": None}
        shop["bucket"], shop["photos"] = photos[0][0], photos[0][1]["things"]
    return {"offices": offices, "shop": shop, "cloud": next((n[len(NAME):] for n in buckets if n.startswith(NAME)), None)}


# ------------------------------------------------------------------ keep the files on the right drive
def fill_shop(bucket):
    s3 = client("s3")
    for i in range(24):
        s3.put_object(Bucket=bucket, Key=f"tulip-{i + 1:02}.jpg", Body=b"a photo of a tulip")


def settle(w, seen, rebuilding=False):
    """Compare what is in the cloud with what we remember, and move the patient files along."""
    changed = False
    first = STORY["first_files"]
    for key, o in seen["offices"].items():
        drive = o.get("drive")
        if not drive:
            continue
        known = w["drives"].get(key)
        if known is None:
            n = first.get(key, 0)
            w["drives"][key] = {"id": drive, "files": n}
            w["copies"][key] = {"files": n, "when": "last night"} if n else {"files": 0, "when": None}
            changed = True
        elif known["id"] != drive:
            if rebuilding:
                known["id"] = drive
            else:
                w["events"].append({"kind": "lost", "office": key, "files": known["files"], "at": int(time.time())})
                known.update(id=drive, files=0)
            changed = True
        if o.get("staff") is not None and w["staff"].get(key) != o["staff"]:
            w["staff"][key] = o["staff"]
            changed = True
    for key in list(w["drives"]):
        if key not in seen["offices"] and not rebuilding:
            gone = w["drives"].pop(key)
            w["events"].append({"kind": "lost", "office": key, "files": gone["files"], "at": int(time.time())})
            changed = True
    shop = seen["shop"]
    if shop and shop.get("bucket"):
        if not w["shop"].get("filled"):
            fill_shop(shop["bucket"])
            shop["photos"] = 24
            w["shop"] = {"filled": True, "photos": 24}
            changed = True
        elif w["shop"].get("photos") != shop["photos"]:
            w["shop"]["photos"] = shop["photos"]
            changed = True
    return changed


# ------------------------------------------------------------------ remember the last file that was applied
def state_mark(folder):
    try:
        with open(os.path.join(folder, "terraform.tfstate")) as f:
            s = json.load(f)
        return f"{s.get('lineage')}-{s.get('serial')}"
    except (OSError, ValueError):
        return None


FILES = {"office": (ROOT, "office.tf"), "shop": (os.path.join(ROOT, "flower-shop"), "shop.tf")}


def remember_applied(w):
    changed = False
    for name, (folder, tf) in FILES.items():
        mark = state_mark(folder)
        if mark and w.get("mark_" + name) != mark:
            os.makedirs(os.path.join(KEEP, "applied"), exist_ok=True)
            dst = os.path.join(KEEP, "applied", tf)
            if os.path.exists(dst):
                shutil.copy(dst, dst + ".before")
            shutil.copy(os.path.join(folder, tf), dst)
            w["mark_" + name] = mark
            changed = True
    return changed


# ------------------------------------------------------------------ change the staff list by hand
def set_staff_by_hand(o, staff):
    text = re.sub(r"open-patient-files-for.*", "open-patient-files-for " + " ".join(staff), o["server_text"])
    client("ec2", o["place"]).modify_instance_attribute(
        InstanceId=o["server"], UserData={"Value": base64.b64encode(text.encode())})


# ------------------------------------------------------------------ the one button
def tf(args, folder, **env):
    return subprocess.run(["terraform", *args], cwd=folder, capture_output=True, text=True,
                          env={**os.environ, "TF_IN_AUTOMATION": "1", **env})


def build_one(name, say):
    folder, file = FILES[name]
    for f in (file, file + ".before"):
        src = os.path.join(KEEP, "applied", f)
        if not os.path.exists(src):
            continue
        work = os.path.join(KEEP, "build-" + name)
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        shutil.copy(src, os.path.join(work, file))
        shutil.copy(os.path.join(ROOT, "practice-cloud.tf"), work)
        shutil.copy(os.path.join(folder, ".terraform.lock.hcl"), work)
        state = os.path.join(folder, "terraform.tfstate")
        for s in (state, state + ".backup"):
            if os.path.exists(s):
                os.remove(s)
        for _ in range(3):
            r = tf(["apply", "-auto-approve", "-no-color", "-input=false", "-state=" + state], work,
                   TF_DATA_DIR=os.path.join(folder, ".terraform"))
            if r.returncode == 0:
                return True
            with open(os.path.join(KEEP, "rebuild.log"), "a") as log:
                log.write(r.stdout + r.stderr)
            # After a stop, the Amazon plug-in can be too slow to start. That isn't the file's fault, so try the same file again.
            if not re.search(r"plugin.*(timeout|did not respond|start)|timeout.*plugin", r.stdout + r.stderr, re.I | re.S):
                break
    return False


def warm_up():
    """The first read of Terraform's Amazon plug-in is slow after a stop. Reading it once from front to back makes the next read fast."""
    cache = os.environ.get("TF_PLUGIN_CACHE_DIR", "/nowhere")
    for path in glob.glob(os.path.join(cache, "**", "terraform-provider-*"), recursive=True):
        if os.path.isfile(path):
            with open(path, "rb") as f:
                while f.read(1 << 22):
                    pass


def rebuild(say=print):
    with Lock():
        w = load()
        keep_staff = dict(w["staff"])
        w["busy"] = REBUILD
        save(w)
        trouble = False
        try:
            start_cloud()
            wipe_cloud()
            for name, what in (("office", "Teacup Dental"), ("shop", "Two Tulips")):
                if os.path.exists(os.path.join(KEEP, "applied", FILES[name][1])):
                    say(f"Building {what} from the last file you applied...")
                    if not build_one(name, say):
                        say(f"{what} did not build. Look in .practice/rebuild.log")
                        trouble = True
                w["mark_" + name] = state_mark(FILES[name][0])
            seen = look()
            for key, o in seen["offices"].items():
                want = keep_staff.get(key)
                if want is not None and want != o.get("staff") and o.get("server"):
                    set_staff_by_hand(o, want)
                    o["staff"] = want
            w["shop"].pop("filled", None)
            settle(w, seen, rebuilding=True)
            w["cloud"], w["built"] = sign_cloud(), time.time()
        except BaseException:
            trouble = True
            raise
        finally:
            w.pop("busy", None)
            w["trouble"] = trouble   # an office that didn't get built again hasn't lost its patient files
            save(w)
        say("The practice cloud is ready.")


def start_tuesday():
    """A week goes by at the offices."""
    with Lock():
        w = load()
        seen = look()
        new = [o for k, o in seen["offices"].items() if k != "duluth"]
        if w["day"] >= 2 or not new:
            return False
        o = new[0]
        t = STORY["tuesday"]
        staff = sorted(set(o["staff"]) | {t["who"]})
        set_staff_by_hand(o, staff)
        w["staff"][o["key"]] = staff
        w["drives"][o["key"]]["files"] = t["files"]
        w["copies"][o["key"]] = {"files": t["copy"], "when": "Monday night"}
        if "duluth" in w["drives"]:
            w["drives"]["duluth"]["files"] = t["duluth"]
            w["copies"]["duluth"] = {"files": t["duluth"], "when": "Monday night"}
        w["day"], w["new_office"] = 2, o["key"]
        save(w)
        return True


def answer(text):
    """The student writes back to Dr. Tate. She answers what is true at the office right now."""
    text = " ".join(str(text or "").split())[:300]
    with Lock():
        w = load()
        if w["day"] < 2 or not text or len(w.get("answers", [])) >= 6:
            return False
        o = look()["offices"].get(w.get("new_office")) or {}
        up = STORY["tuesday"]["sign_word"].lower() in (o.get("sign") or "").lower()
        w.setdefault("answers", []).append({"text": text, "up": up})
        save(w)
        return True


def locked():
    """Which blocks of the last applied office.tf have a lock on them."""
    try:
        with open(os.path.join(KEEP, "applied", "office.tf")) as f:
            text = re.sub(r"(?m)(#|//).*$", "", f.read())
    except OSError:
        return []
    return [n for n, b in re.findall(r'(?ms)^resource\s+"[^"]+"\s+"([^"]+)"\s*\{(.*?)^\}', text)
            if re.search(r"prevent_destroy\s*=\s*true", b)]


def bring_back(key):
    """Put the last night copy back onto the drive the office has now."""
    with Lock():
        w = load()
        d, c = w["drives"].get(key), w["copies"].get(key)
        if not d or not c or not c["files"] or d["files"] >= c["files"]:
            return False
        w["events"].append({"kind": "back", "office": key, "files": c["files"], "at": int(time.time())})
        d["files"] = c["files"]
        save(w)
        return True


def branch():
    """The branch the student is on, read from git's own file."""
    try:
        with open(os.path.join(ROOT, ".git", "HEAD")) as f:
            return f.read().strip().rsplit("heads/", 1)[-1]
    except OSError:
        return ""


def watch_once():
    """The Desk calls this every second or so. None means there's no cloud, or it's a new one that isn't built yet."""
    if not alive():
        return None
    try:
        lock = Lock(5).__enter__()
    except TimeoutError:   # a rebuild has it
        return None
    try:
        w = load()
        if w.get("busy"):
            return None
        seen = look()
        if not finished(w, seen):   # it's empty because it's new, so nothing in it counts as lost
            return None
        trouble = bool(w.get("trouble"))
        busy = any(os.path.exists(os.path.join(f, ".terraform.tfstate.lock.info")) for f, _ in FILES.values())
        a = settle(w, seen, rebuilding=trouble) if not busy else False
        if trouble and not busy and set(w["drives"]) <= set(seen["offices"]) and (seen["shop"] or not w["shop"].get("filled")):
            w["trouble"], a = False, True
        b = remember_applied(w) if not busy else False
        c = w["day"] >= 2 and not w.get("tonight") and branch().lower().startswith(STORY["tonight"]["branch"])
        if c:
            w["tonight"] = True
        if a or b or c:
            save(w)
    finally:
        lock.__exit__()
    seen["world"] = w
    seen["terraform_running"] = busy
    return seen


# ------------------------------------------------------------------ when the codespace starts, and when it opens
def behind(*args):
    """Runs this file again in the background, so nobody has to wait for it."""
    os.makedirs(KEEP, exist_ok=True)
    with open(os.path.join(KEEP, "start.log"), "ab") as log:
        subprocess.Popen([sys.executable, os.path.abspath(__file__), *args], stdout=log, stderr=log,
                         stdin=subprocess.DEVNULL, start_new_session=True, cwd=ROOT)


def set_busy(words):
    with Lock():
        w = load()
        w.pop("busy", None)
        if words:
            w["busy"] = words
        save(w)


def mend():
    """The cloud first, and alone, because the disk is slow after a stop. Then Terraform's plug-in. Then everything that was in the cloud."""
    with Working():
        try:
            if not alive():
                set_busy(REBUILD if applied() else "Starting the practice cloud")
            start_cloud()
            with Lock():
                w = load()
                ready = finished(w, look())
                if not ready and not applied():   # a new cloud, and nothing to build in it
                    w["cloud"], w["trouble"], ready = sign_cloud(), False, True
                    save(w)
            if not ready:
                warm_up()
                rebuild()
        except BaseException:
            with Lock():
                w = load()
                w["trouble"] = bool(applied())
                save(w)
            raise
        finally:
            set_busy(None)


def rebuild_now():
    """The Rebuild button, and ./rebuild."""
    asked = time.time()
    with Working():
        w = load()
        if w.get("built", 0) > asked and not w.get("trouble"):   # it was already being built, and that's done now
            print("The practice cloud is ready.")
            return
        rebuild()


def wake():
    """Says it's busy before the cloud is there, so the Desk can open right away."""
    if not alive():
        set_busy(REBUILD if applied() else "Starting the practice cloud")
    behind("mend")
    behind("desk-later")
    print("Your practice cloud is getting ready. The Desk shows you when it's done.")


def desk_later():
    """For when nobody opens the codespace in a browser."""
    time.sleep(90)
    if not desk_since():
        start_desk()


def desk_since():
    """When the Desk started, or 0 when it isn't running."""
    try:
        return json.load(urllib.request.urlopen(DESK + "/api/hello", timeout=2)).get("since", 1)
    except Exception:
        return 0


def start_desk(gap=0):
    """Starts the Desk, or starts it again. VS Code only shows its name, and the box about it, when the Desk starts while VS Code is open."""
    asked = time.time()
    os.makedirs(KEEP, exist_ok=True)
    with open(os.path.join(KEEP, "desk.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        since = desk_since()
        if since > asked:   # somebody else just did it
            return
        if since:
            try:
                urllib.request.urlopen(urllib.request.Request(DESK + "/api/stop", data=b"", method="POST"), timeout=2).read()
            except Exception:
                pass
        time.sleep(gap)
        with open(os.path.join(KEEP, "desk.log"), "ab") as log:
            subprocess.Popen([sys.executable, os.path.join(HERE, "desk.py")], stdout=log, stderr=log,
                             stdin=subprocess.DEVNULL, start_new_session=True, cwd=ROOT)
        for _ in range(100):
            if desk_since():
                return
            time.sleep(0.1)


def first_time(who):
    """True once for each start of the codespace. This folder is empty again after a stop."""
    marks = os.environ.get("DESK_MARKS") or ("/dev/shm" if os.path.isdir("/dev/shm") else tempfile.gettempdir())
    try:
        os.close(os.open(os.path.join(marks, "desk-opened-" + who), os.O_CREAT | os.O_EXCL))
        return True
    except OSError:
        return False


def address():
    name = os.environ.get("CODESPACE_NAME")
    where = os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "app.github.dev")
    return f"https://{name}-8080.{where}" if name else DESK


def desk():
    """Runs when VS Code opens, and again when its first terminal opens. A box can keep the terminal waiting, so both count."""
    who = sys.argv[2] if len(sys.argv) > 2 else "code"
    if first_time(who) or not desk_since():
        behind("desk-behind")
    print("The Desk: " + address())


def up():
    mend()
    if not desk_since():
        start_desk()
    print("The practice cloud is running. Open the Desk on port 8080.")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "up"
    {"up": up, "rebuild": rebuild_now, "wake": wake, "mend": mend, "desk-later": desk_later, "desk": desk,
     "desk-behind": lambda: start_desk(gap=5)}[what]()
