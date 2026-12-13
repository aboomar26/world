"""Local browser interface shared by both simulations."""

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


STATIC_DIR = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/world.css": ("world.css", "text/css; charset=utf-8"),
    "/world.js": ("world.js", "text/javascript; charset=utf-8"),
    "/controls.js": ("controls.js", "text/javascript; charset=utf-8"),
}


class Session:
    def __init__(self, advance, snapshot, interval, speed, controls):
        self.advance, self.snapshot, self.interval = advance, snapshot, interval
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.paused, self.error = False, None
        self.speed, self.controls = speed, controls
        self.changed = threading.Event()

    def run(self):
        while not self.stop.is_set():
            with self.lock:
                if not self.paused:
                    try:
                        self.advance()
                    except OSError as error:
                        self.error = f"The simulation could not save its log: {error}"
                        self.paused = True
            self.changed.wait(self.interval / self.speed)
            self.changed.clear()

    def state_json(self):
        with self.lock:
            return self._state_json()

    def _state_json(self):
        return json.dumps(dict(self.snapshot(), paused=self.paused, error=self.error, speed=self.speed)).encode("utf-8")

    def set_paused(self, paused):
        with self.lock:
            if self.error is None:
                self.paused = paused
            return json.dumps({"paused": self.paused}).encode("utf-8")

    def apply_settings(self, settings):
        with self.lock:
            if settings.get("kind") == "speed":
                speed = settings.get("speed")
                if type(speed) not in (int, float) or speed not in (0.25, 0.5, 1, 2):
                    raise ValueError("Choose one of the listed speeds.")
                self.speed = speed
                self.changed.set()
            else:
                self.controls(settings)
            return self._state_json()


def run_web(advance, snapshot, *, interval, port, open_browser, on_start=None, speed=1, controls=None):
    session = Session(advance, snapshot, interval, speed, controls)
    assets = {route: ((STATIC_DIR / filename).read_bytes(), media_type)
              for route, (filename, media_type) in ASSETS.items()}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def valid_host(self):
            _, port = self.server.server_address
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def respond(self, body, media_type, status=200):
            self.send_response(status)
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass

        def do_GET(self):
            if not self.valid_host():
                self.send_error(403)
            elif self.path == "/api/state":
                self.respond(session.state_json(), "application/json")
            elif self.path in assets:
                self.respond(*assets[self.path])
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.valid_host() or self.headers.get("Origin") not in (None, f"http://{self.headers.get('Host')}"):
                self.send_error(403)
                return
            settings_route = self.path == "/api/settings" and controls is not None
            if self.path != "/api/pause" and not settings_route:
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Expected a JSON object under 8 KB.")
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError("Expected a JSON object.")
                if settings_route:
                    result = session.apply_settings(data)
                elif type(data.get("paused")) is bool:
                    result = session.set_paused(data["paused"])
                else:
                    raise ValueError("Expected a boolean paused field.")
            except ValueError as error:
                self.respond(json.dumps({"error": str(error)}).encode("utf-8"), "application/json", 400)
                return
            self.respond(result, "application/json")

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Simulation running at {url} (Ctrl+C to stop)", flush=True)
        if on_start is not None:
            on_start()
        worker = threading.Thread(target=session.run, daemon=True)
        worker.start()
        try:
            if open_browser:
                webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            session.stop.set()
            session.changed.set()
            worker.join()


def character_state(person, *, details, meters, equipment=None, speech=None):
    return dict(name=person.name, color=person.color, x=person.x, y=person.y,
                busy=person.busy, details=details, meters=meters,
                equipment=equipment, trust=person.trust, speech=speech)
