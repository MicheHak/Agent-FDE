#!/usr/bin/env python3
"""Local monitor server: port reserved by bind(0), quiet access log."""
import argparse
import functools
import json
import os
import re
import signal
import sys
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class MonitorHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        self.range_remaining = None
        requested = self.headers.get("Range", "")
        # A single byte range is enough for append-only logs. Other forms
        # keep the standard full-response behavior (including directories).
        match = re.fullmatch(r"bytes=(\d+)-(\d*)", requested)
        path = Path(self.translate_path(self.path))
        if not match or not path.is_file():
            return super().send_head()
        try:
            stream = path.open("rb")
        except OSError:
            return super().send_head()
        size = os.fstat(stream.fileno()).st_size
        start = int(match[1])
        end = min(int(match[2]), size - 1) if match[2] else size - 1
        if start >= size or end < start:
            stream.close()
            self.send_response(416)
            self.send_header("Content-Range", "bytes */{}".format(size))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return None
        stream.seek(start)
        self.range_remaining = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", "bytes {}-{}/{}".format(start, end, size))
        self.send_header("Content-Length", str(self.range_remaining))
        self.end_headers()
        return stream

    def copyfile(self, source, outputfile):
        if self.range_remaining is None:
            return super().copyfile(source, outputfile)
        remaining = self.range_remaining
        while remaining:
            block = source.read(min(65536, remaining))
            if not block:
                break
            outputfile.write(block)
            remaining -= len(block)

    def log_message(self, fmt, *args):
        # Les 200/304/404 attendus du polling ne remplissent pas le disque.
        if len(args) > 1 and str(args[1]).isdigit() and int(args[1]) >= 500:
            super().log_message(fmt, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def refused(self):
        # A foreign Host means a page from elsewhere reached us (DNS rebinding);
        # a link resolving outside the root would serve any file on the disk.
        port = self.server.server_port
        if self.headers.get("Host", "") not in ("127.0.0.1:%d" % port, "localhost:%d" % port):
            self.send_error(403)
            return True
        root = Path(self.directory).resolve()
        target = Path(self.translate_path(self.path)).resolve()
        if target != root and root not in target.parents:
            self.send_error(404)
            return True
        return False

    def do_HEAD(self):
        if not self.refused():
            super().do_HEAD()

    def do_GET(self):
        if self.refused():
            return
        if self.path.split("?", 1)[0] == "/monitor-state.json":
            root = Path(self.directory)
            payload = json.dumps({
                "port": self.server.server_port,
                "locked": (root / ".lock").is_dir(),
                "pausing": (root / ".lock" / "pause").is_file(),
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        super().do_GET()


def serve(directory, port=0):
    root = Path(directory).resolve()
    if not (root / "harness-monitor.html").is_file():
        raise ValueError("harness-monitor.html is missing from the requested folder")
    handler = functools.partial(MonitorHandler, directory=str(root))
    # Le socket reste ouvert entre l'allocation du port et serve_forever.
    with ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        logs = root / "logs"
        logs.mkdir(exist_ok=True)
        state = logs / "monitor.state"
        own_state = "port={}\npid={}\nurl=http://127.0.0.1:{}/harness-monitor.html\n".format(
            server.server_port, os.getpid(), server.server_port)
        temporary = logs / ("monitor.state.part." + str(os.getpid()))
        temporary.write_text(own_state, encoding="utf-8")
        os.replace(temporary, state)
        print("http://127.0.0.1:{}/harness-monitor.html".format(server.server_port), flush=True)
        # Un arrêt par signal (kill, terminal fermé) passe par `finally` : sans
        # quoi monitor.state gardait un port mort (#30).
        # shortcut: un kill -9 ou un TerminateProcess Windows ne s'attrape pas ;
        # l'état reste alors périmé jusqu'au prochain lancement, qui le réécrit.
        for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), lambda *_: sys.exit(0))
        try:
            server.serve_forever()
        finally:
            # Un second serveur peut avoir publié son propre port entre-temps.
            try:
                if state.read_text(encoding="utf-8") == own_state:
                    state.unlink()
            except OSError:
                pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--port", type=int, default=0, help="0: free port assigned by the system")
    args = parser.parse_args()
    try:
        serve(args.directory, args.port)
    except KeyboardInterrupt:
        pass
