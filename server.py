import http.server
import socketserver
import webbrowser

PORT = 8000
Handler = http.server.SimpleHTTPRequestHandler

print(f"Starting game server at http://localhost:{PORT}")
print("Press Ctrl+C in this terminal to stop the server.")

# Automatically open the browser to the game
webbrowser.open(f"http://localhost:{PORT}")

with socketserver.TCPServer(("", PORT), Handler) as httpd:
    httpd.serve_forever()
