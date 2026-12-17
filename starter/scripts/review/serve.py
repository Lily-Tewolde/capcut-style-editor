"""serve.py <work folder> [--port 8765] [--allow <folder> ...]: my review page for one video, on this Mac only.

Everything I need to review for a video sits on one page in my browser, by gate: the videos and stills to look at,
what to look for, each choice as buttons, and a notes box next to every item. My notes save as I type into
<work folder>/review/notes.json, where Claude reads them. Nothing is uploaded and nothing is loaded from the web:
the server listens on 127.0.0.1 only and serves files from the work folder (and any --allow folder) and nothing else.

What's on the page comes from <work folder>/review/review.json, which Claude fills with `add.py`. The page checks
for new items every few seconds, so a test that's just been made shows up without a reload.

Dictation: each notes box has a mic. The page records my voice and sends it to this server, which transcribes it on
this Mac with whisper.cpp (the same local model as my videos) and returns the text; nothing goes to Google or anywhere
else. The audio is deleted once it's transcribed. Needs whisper-cli and ffmpeg; --whisper-model points at the model.

Run: python3 scripts/review/serve.py work/<video>   then open http://127.0.0.1:8765
Standard library only.
"""
import argparse
import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("work")
ap.add_argument("--port", type=int, default=8765)
ap.add_argument("--allow", action="append", default=[])
ap.add_argument("--whisper-model", default=os.environ.get("WHISPER_MODEL", os.path.expanduser(
    "~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin")))
args = ap.parse_args()
WORK = os.path.realpath(args.work)
REVIEW = os.path.join(WORK, "review")
os.makedirs(REVIEW, exist_ok=True)
MANIFEST = os.path.join(REVIEW, "review.json")
NOTES = os.path.join(REVIEW, "notes.json")
ROOTS = [WORK] + [os.path.realpath(a) for a in args.allow]
lock = threading.Lock()
mimetypes.add_type("video/quicktime", ".mov")
mimetypes.add_type("audio/mp4", ".m4a")


def load(path, empty):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return empty


def save_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def allowed(path):
    real = os.path.realpath(path)
    return any(real == r or real.startswith(r + os.sep) for r in ROOTS) and os.path.isfile(real)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            body = open(os.path.join(HERE, "page.html"), "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif u.path == "/api/review":
            with lock:
                st = os.stat(MANIFEST).st_mtime if os.path.exists(MANIFEST) else 0
                self.send_json({"review": load(MANIFEST, {"sections": []}), "notes": load(NOTES, {}), "stamp": st})
        elif u.path.startswith("/files/"):
            self.send_file(unquote(u.path[len("/files/"):]))
        else:
            self.send_error(404)

    def send_file(self, rel):
        path = rel if os.path.isabs(rel) else os.path.join(WORK, rel)
        if not allowed(path):
            self.send_error(404)
            return
        path = os.path.realpath(path)
        size = os.path.getsize(path)
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):   # browsers seek video and audio with range requests
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b))
            end = int(b) if a and b else size - 1
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def dictate(self, audio):
        """My spoken note, transcribed locally: the browser's recording -> 16 kHz WAV (with a little silence in front,
        so whisper doesn't drop the first word) -> whisper-cli -> plain text. Nothing is kept."""
        with tempfile.TemporaryDirectory() as tmp:
            src, wav = os.path.join(tmp, "note.webm"), os.path.join(tmp, "note.wav")
            with open(src, "wb") as f:
                f.write(audio)
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-t", "0.4", "-i", "anullsrc=r=16000:cl=mono",
                            "-i", src, "-filter_complex", "[1:a]aresample=16000,pan=mono|c0=c0[v];[0:a][v]concat=n=2:v=0:a=1",
                            "-c:a", "pcm_s16le", wav], check=True)
            out = subprocess.run(["whisper-cli", "-m", args.whisper_model, "-f", wav, "-l", "en", "-nt", "-np"],
                                 capture_output=True, text=True, check=True).stdout
        return " ".join(line.strip() for line in out.splitlines() if line.strip() and not line.strip().startswith("["))

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length", 0))
        if u.path == "/api/dictate":   # raw audio from the page's mic
            try:
                text = self.dictate(self.rfile.read(n))
            except (subprocess.CalledProcessError, FileNotFoundError) as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
                return
            self.send_json({"ok": True, "text": text})
            return
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            self.send_error(400)
            return
        if u.path == "/api/note":   # {"id", "choice"?, "verdict"?, "note"?}
            with lock:
                notes = load(NOTES, {})
                cur = notes.get(data["id"], {})
                for k in ("choice", "verdict", "note"):
                    if k in data:
                        cur[k] = data[k]
                cur["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
                notes[data["id"]] = cur
                save_atomic(NOTES, notes)
            self.send_json({"ok": True, "updated": cur["updated"]})
        elif u.path == "/api/send":   # {"section"}: I'm done with this section
            with lock:
                notes = load(NOTES, {})
                notes.setdefault("_sent", {})[data["section"]] = time.strftime("%Y-%m-%d %H:%M:%S")
                save_atomic(NOTES, notes)
            self.send_json({"ok": True})
        else:
            self.send_error(404)


srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
print(f"review page for {os.path.basename(WORK)}: http://127.0.0.1:{args.port}", flush=True)
try:
    srv.serve_forever()
except KeyboardInterrupt:
    sys.exit(0)
