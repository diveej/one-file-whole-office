"""The Desk: a page that shows what is in the practice cloud right now."""
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import practice

WEB = os.path.join(practice.HERE, "web")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml"}
since = time.time()
now = {"state": "starting"}
job = None   # the rebuild that a click on the Desk started


def picture(seen):
    """Turns what practice.py saw into what the page draws."""
    w = seen["world"]
    offices, locks = [], practice.locked()
    for key in sorted(seen["offices"], key=lambda k: (k != "duluth", k)):
        o = {k: v for k, v in seen["offices"][key].items() if k != "server_text"}
        o["files"] = w["drives"].get(key, {}).get("files", 0)
        o["copy"] = w["copies"].get(key, {})
        o["locks"] = locks
        o["events"] = [e for e in w["events"] if e["office"] == key]
        offices.append(o)
    return {"state": "up", "busy": None, "trouble": bool(w.get("trouble")), "day": w["day"],
            "answers": w.get("answers", []), "working": seen["terraform_running"], "shop": seen["shop"], "offices": offices,
            "tonight": bool(w.get("tonight")),
            "messages": (practice.STORY["messages"] if w["day"] >= 2 else []) + ([practice.STORY["tonight"]["message"]] if w.get("tonight") else [])}



def rebuilding():
    """True from the click until the rebuild is done, so the Desk never says it's running in between."""
    return job is not None and job.poll() is None


def run(what):
    global job
    with open(os.path.join(practice.KEEP, "rebuild.log"), "ab") as log:
        job = subprocess.Popen([sys.executable, os.path.join(practice.HERE, "practice.py"), what],
                               stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)


def say_building():
    global now
    now = {**now, "state": "building", "busy": practice.load().get("busy") or (practice.REBUILD if practice.applied() else "Starting the practice cloud")}


def keep_looking():
    """Draws what is there. When the cloud is off, or it's a new one that nobody is building, it gets that going by itself."""
    global now
    off_since, tries = 0, 0
    while True:
        try:
            if rebuilding() or practice.working():
                off_since = 0
                say_building()
            else:
                seen = practice.watch_once()
                if seen is not None:
                    now, off_since, tries = picture(seen), 0, 0
                else:
                    off_since = off_since or time.time()
                    if tries >= 3:
                        now = {**now, "state": "down", "busy": None}
                    elif now["state"] != "up" or time.time() - off_since > 6:   # one slow answer isn't a cloud that's off
                        say_building()
                    if tries < 3 and time.time() - off_since > 20:
                        tries, off_since = tries + 1, 0
                        run("mend")
        except Exception as e:
            print("look failed:", repr(e), file=sys.stderr, flush=True)
        time.sleep(1.2)


class Desk(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, kind="application/json", code=200):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/hello":
            return self.send({"ok": True, "since": since})
        if path == "/api/world":
            return self.send(now)
        name = os.path.normpath(path.lstrip("/") or "index.html")
        file = os.path.join(WEB, name)
        if name.startswith("..") or not os.path.isfile(file):
            return self.send({"error": "not here"}, code=404)
        with open(file, "rb") as f:
            self.send(f.read(), TYPES.get(os.path.splitext(name)[1], "application/octet-stream"))

    def do_POST(self):
        body = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 20000))
        if self.path == "/api/rebuild":
            if rebuilding():
                return self.send({"ok": True})
            run("rebuild")
            say_building()
            return self.send({"ok": True})
        if self.path == "/api/stop":   # practice.py is about to start it again
            self.send({"ok": True})
            self.wfile.flush()
            os._exit(0)
        if self.path == "/api/tuesday":
            return self.send({"ok": practice.start_tuesday()})
        if self.path == "/api/answer":
            try:
                text = json.loads(body).get("text")
            except (ValueError, AttributeError):
                text = ""
            return self.send({"ok": practice.answer(text)})
        if self.path.startswith("/api/bring-back/"):
            return self.send({"ok": practice.bring_back(self.path.rsplit("/", 1)[1])})
        self.send({"error": "not here"}, code=404)


if __name__ == "__main__":
    os.makedirs(practice.KEEP, exist_ok=True)
    if practice.working() or practice.load().get("busy"):
        say_building()
    threading.Thread(target=keep_looking, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("DESK_PORT", 8080))), Desk).serve_forever()
