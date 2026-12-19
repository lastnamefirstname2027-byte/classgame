import http.server
import json
import os
import re
import socket
import socketserver
import threading
import time
import webbrowser

import carball
import tankarena

HOST = "0.0.0.0"  # listen on every network interface
PORT = int(os.environ.get("PORT", 8000))
DATA_FILE = os.environ.get("DATA_FILE", "scores.json")
# By default one PC = one IP address. Set PC_ID=browser to identify by browser instead
# (use this if every PC shows up with the same IP, e.g. Docker Desktop on Windows/Mac).
BY_BROWSER = os.environ.get("PC_ID", "ip").lower() == "browser"


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


LAN_IP = lan_ip()
LOCK = threading.Lock()
SEEN = {}          # pc_id -> time of last request from that PC
ONLINE_WINDOW = 15  # seconds without a request before a PC counts as offline


def load():
    try:
        with open(DATA_FILE, encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save():
    folder = os.path.dirname(DATA_FILE)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(players, f)
    os.replace(tmp, DATA_FILE)


def clean_name(v):
    return re.sub(r"[^\w \-]", "", str(v)).strip().upper()[:12]


players = load()  # { pc_id: {"name": str, "score": int} }


def state(pid):
    now = time.time()
    SEEN[pid] = now
    for k in [k for k, t in SEEN.items() if now - t > ONLINE_WINDOW]:
        del SEEN[k]
    ranked = sorted(players.items(), key=lambda kv: -kv[1]["score"])
    rows = [{"n": p["name"], "s": p["score"], "me": k == pid} for k, p in ranked if p["score"] > 0][:8]
    me = players.get(pid)
    return {"online": len(SEEN), "scores": rows, "me": {"name": me["name"], "best": me["score"]} if me else None}


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")   # browsers must never reuse an old copy of a page
        super().end_headers()

    def pc_id(self, cid=""):
        if BY_BROWSER and cid:
            return "b:" + str(cid)[:64]
        ip = self.client_address[0]
        return LAN_IP if ip in ("127.0.0.1", "::1") else ip  # host PC via localhost = same PC

    def reply(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    ROUTES = {"/": "/hub.html", "/stardrift": "/index.html", "/carball": "/carball.html",
              "/tanks": "/tanks.html"}

    def do_GET(self):
        route = self.path.split("?")[0]
        if route == "/ws":
            return carball.serve(self)
        if route == "/ws-tank":
            return tankarena.serve(self)
        if route == "/api/live":   # read-only: the home page must not count as a player
            with LOCK:
                now = time.time()
                sd = sum(1 for t in SEEN.values() if now - t <= ONLINE_WINDOW)
            return self.reply({"stardrift": {"playing": sd}, "carball": carball.live(),
                               "tanks": tankarena.live()})
        if route == "/api/lobbies":
            return self.reply(carball.summary())
        if route == "/api/tanks-best":
            return self.reply(tankarena.best())
        if route == "/api/state":
            with LOCK:
                return self.reply(state(self.pc_id(self.headers.get("X-Cid", ""))))
        # Always send the current file. File dates come from whichever machine built the image, and a
        # wrong clock there made browsers that saved a page earlier get "not modified" and keep the old game.
        del self.headers["If-Modified-Since"]
        if route in self.ROUTES:
            self.path = self.ROUTES[route]
        elif not route.endswith((".html", ".js", ".css", ".ico")):  # never serve server.py / scores.json
            return self.send_error(404)
        super().do_GET()

    def do_POST(self):
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 1024)
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            return self.reply({"error": "Bad request."}, 400)
        pid = self.pc_id(body.get("cid", ""))
        path = self.path.split("?")[0]

        with LOCK:
            if path == "/api/register":
                if pid not in players:  # a PC that already has a name keeps it
                    name = clean_name(body.get("name", ""))
                    if not name:
                        return self.reply({"error": "Enter a pilot name (letters and numbers)."}, 400)
                    if any(p["name"].lower() == name.lower() for p in players.values()):
                        return self.reply({"error": f"{name} is taken by another PC. Pick a different name."}, 409)
                    players[pid] = {"name": name, "score": 0}
                    save()
                return self.reply(state(pid))

            if path == "/api/score":
                if pid not in players:
                    return self.reply({"error": "Pick a pilot name first."}, 403)
                try:
                    score = int(body.get("score", 0))
                except (TypeError, ValueError):
                    return self.reply({"error": "Bad score."}, 400)
                score = max(0, min(score, 10_000_000))
                if score > players[pid]["score"]:  # only the personal best is kept
                    players[pid]["score"] = score
                    save()
                return self.reply(state(pid))

            if path == "/api/rename":  # same PC, same single entry, new name
                if pid not in players:
                    return self.reply({"error": "Pick a pilot name first."}, 403)
                name = clean_name(body.get("name", ""))
                if not name:
                    return self.reply({"error": "Enter a pilot name (letters and numbers)."}, 400)
                if any(k != pid and p["name"].lower() == name.lower() for k, p in players.items()):
                    return self.reply({"error": f"{name} is taken by another PC. Pick a different name."}, 409)
                players[pid]["name"] = name
                save()
                return self.reply(state(pid))

        self.reply({"error": "Not found."}, 404)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


in_docker = os.path.exists("/.dockerenv")

print("Stardrift server is running.")
print(f"  On this PC:        http://localhost:{PORT}")
if in_docker:
    print(f"  From other PCs:    http://<host-PC-IP>:{PORT}  (run the container with -p {PORT}:{PORT})")
else:
    print(f"  From other PCs:    http://{LAN_IP}:{PORT}")
print(f"  Scores file:       {os.path.abspath(DATA_FILE)}")
print("Press Ctrl+C in this terminal to stop the server.")

if not in_docker:
    webbrowser.open(f"http://localhost:{PORT}")

with Server((HOST, PORT), Handler) as httpd:
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")