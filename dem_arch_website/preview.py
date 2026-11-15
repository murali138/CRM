"""
DEM ARCH — Local Development Preview Server
Runs an HTTP server on port 3000 and automatically opens the browser.
"""
import http.server
import socketserver
import webbrowser
import os
import sys

PORT = 3000

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(os.path.abspath(__file__)), **kwargs)

def run():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        url = f"http://localhost:{PORT}"
        print("=" * 60)
        print("🏛️  DEM ARCH Architecture Studio Website")
        print(f"👉 Live Local Preview: {url}")
        print("💡 Press Ctrl+C to stop the server")
        print("=" * 60)
        webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down preview server...")

if __name__ == "__main__":
    run()
