import http.server
import json
import os
import socket
import socketserver
import threading
import deathrace
import halloffame
import rumble
import webbrowser

import carball
import tankarena

HOST = "0.0.0.0"  # listen on every network interface
PORT = int(os.environ.get("PORT", 8000))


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


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header(
            "Cache-Control", "no-store"
        )  # browsers must never reuse an old copy of a page
        super().end_headers()

    def reply(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    ROUTES = {
        "/": "/hub.html",
        "/deathrace": "/deathrace.html",
        "/carball": "/carball.html",
        "/tanks": "/tanks.html",
        "/rumble": "/rumble.html",
    }

    def do_GET(self):
        route = self.path.split("?")[0]
        if route == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if route == "/ws-race":
            return deathrace.serve(self)
        if route == "/ws":
            return carball.serve(self)
        if route == "/ws-tank":
            return tankarena.serve(self)
        if route == "/ws-rumble":
            return rumble.serve(self)
        if route == "/api/live":  # read-only: the home page must not count as a player
            return self.reply(
                {
                    "deathrace": deathrace.live(),
                    "carball": carball.live(),
                    "tanks": tankarena.live(),
                    "rumble": rumble.live(),
                }
            )
        if route == "/api/join":
            local = self.client_address[0] == "127.0.0.1"
            return self.reply({"host": LAN_IP if local and not in_docker else None})
        if route == "/api/lobbies":
            return self.reply(carball.summary())
        if route == "/api/tanks-best":
            return self.reply(tankarena.best())
        if route == "/api/hall":
            return self.reply(halloffame.summary(tankarena.best()["best"][:5]))
        # Always send the current file. File dates come from whichever machine built the image, and a
        # wrong clock there made browsers that saved a page earlier get "not modified" and keep the old game.
        del self.headers["If-Modified-Since"]
        if route in self.ROUTES:
            self.path = self.ROUTES[route]
        elif route not in ("/rumble-city.png", "/rumble-fighters.png",
                            "/rumble-venues.png", "/rumble-chai.png") and not route.endswith(
            (".html", ".js", ".css", ".ico")
        ):  # never serve server.py / scores.json
            return self.send_error(404)
        super().do_GET()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


in_docker = os.path.exists("/.dockerenv")

threading.Thread(target=deathrace.loop, daemon=True).start()
print("Lab Games server is running.")
print(f"  On this PC:        http://localhost:{PORT}")
if in_docker:
    print(
        f"  From other PCs:    http://<host-PC-IP>:{PORT}  (run the container with -p {PORT}:{PORT})"
    )
else:
    print(f"  From other PCs:    http://{LAN_IP}:{PORT}")
print("Press Ctrl+C in this terminal to stop the server.")

if not in_docker and not os.getenv("NO_BROWSER"):
    webbrowser.open(f"http://localhost:{PORT}")

with Server((HOST, PORT), Handler) as httpd:
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
