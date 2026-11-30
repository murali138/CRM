"""
Hostinger Web Hosting (Cloud / Business / Shared) WSGI Entrypoint.
Compatible with Phusion Passenger, LiteSpeed Web Server, and standard WSGI servers (Gunicorn, uWSGI, Waitress).

How to use in Hostinger hPanel:
1. Upload this codebase to your Hostinger domain root (e.g. /domains/yourdomain.com/public_html or a subfolder).
2. Go to Hostinger hPanel -> Advanced / Websites -> "Setup Python App" (or CloudLinux Python selector).
3. Select Python version (3.10, 3.11, or 3.12).
4. Set Application root to your uploaded directory.
5. Set Application startup file to: passenger_wsgi.py
6. Set Application entry point to: application
7. Click "Create" or "Restart".
"""
import os
import sys
import io

# Ensure root directory is on Python path
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from crm_app.database import init_db
from crm_app.repository import CRMRepository
from crm_app.server import CRMRequestHandler, STATIC_DIR

# Initialize database (routes to Turso Cloud SQL) and Repository
try:
    init_db(seed_if_empty=True)
    CRMRequestHandler.repo = CRMRepository()
except Exception as e:
    sys.stderr.write(f"[Hostinger WSGI] Initialization error: {e}\n")

class _WSGISocket:
    """Socket emulator for bridging standard library HTTPRequestHandler to WSGI."""
    def __init__(self, req_bytes: bytes):
        self.rfile = io.BytesIO(req_bytes)
        self.wfile = io.BytesIO()

    def makefile(self, mode: str, *args, **kwargs):
        if "r" in mode:
            return self.rfile
        return self.wfile

    def sendall(self, b: bytes):
        self.wfile.write(b)

def application(environ, start_response):
    """WSGI callable for Hostinger Phusion Passenger."""
    try:
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "/")
        qs = environ.get("QUERY_STRING", "")
        full_path = path + ("?" + qs if qs else "")

        # Build raw HTTP request headers
        headers_list = [f"{method} {full_path} HTTP/1.1\r\n"]
        for key, val in environ.items():
            if key.startswith("HTTP_"):
                header_name = key[5:].replace("_", "-").title()
                headers_list.append(f"{header_name}: {val}\r\n")
            elif key in ("CONTENT_TYPE", "CONTENT_LENGTH") and val:
                header_name = key.replace("_", "-").title()
                headers_list.append(f"{header_name}: {val}\r\n")
        headers_list.append("\r\n")

        req_bytes = "".join(headers_list).encode("latin-1")
        content_length = int(environ.get("CONTENT_LENGTH") or 0)
        if content_length > 0 and "wsgi.input" in environ:
            req_body = environ["wsgi.input"].read(content_length)
            req_bytes += req_body

        remote_addr = environ.get("REMOTE_ADDR", "127.0.0.1")
        sock = _WSGISocket(req_bytes)

        # Ensure repo is initialized
        if CRMRequestHandler.repo is None:
            CRMRequestHandler.repo = CRMRepository()

        # Handle request via CRMRequestHandler
        CRMRequestHandler(sock, (remote_addr, 0), None)
        raw_response = sock.wfile.getvalue()

        # Parse response into WSGI status and headers
        header_part, _, body_part = raw_response.partition(b"\r\n\r\n")
        lines = header_part.split(b"\r\n")
        status_line = lines[0].decode("latin-1") if lines else "HTTP/1.1 200 OK"
        status = status_line.split(" ", 1)[1] if " " in status_line else "200 OK"

        resp_headers = []
        for line in lines[1:]:
            if b":" in line:
                name, value = line.split(b":", 1)
                resp_headers.append((name.decode("latin-1").strip(), value.decode("latin-1").strip()))

        start_response(status, resp_headers)
        return [body_part]

    except Exception as exc:
        sys.stderr.write(f"[Hostinger WSGI Exception] {exc}\n")
        status = "500 Internal Server Error"
        err_body = f'{{"error": "Hostinger WSGI Server Error: {str(exc)}", "success": false}}'.encode("utf-8")
        headers = [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(err_body))),
            ("Access-Control-Allow-Origin", "*")
        ]
        start_response(status, headers)
        return [err_body]
