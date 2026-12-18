import http.server
import os
import socket
import socketserver
import webbrowser

HOST = "0.0.0.0"  # listen on every network interface, not just localhost
PORT = int(os.environ.get("PORT", 8000))


def lan_ip():
    """Best-effort guess of this machine's address on the local network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is actually sent
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Stop browsers on other PCs from showing an old copy of the game
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True  # restart quickly without "address in use"
    daemon_threads = True       # many PCs can play at the same time


in_docker = os.path.exists("/.dockerenv")

print("Stardrift server is running.")
print(f"  On this PC:        http://localhost:{PORT}")
if in_docker:
    print(f"  From other PCs:    http://<host-PC-IP>:{PORT}  (run the container with -p {PORT}:{PORT})")
else:
    print(f"  From other PCs:    http://{lan_ip()}:{PORT}")
print("Press Ctrl+C in this terminal to stop the server.")

# Only open a browser when running directly on a desktop, not inside Docker
if not in_docker:
    webbrowser.open(f"http://localhost:{PORT}")

with Server((HOST, PORT), Handler) as httpd:
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")