"""Multi-threaded HTTP Server for GigBridge Freelancing Platform."""
import base64
import json
import mimetypes
import os
import re
import secrets
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional

from .database import UPLOADS_DIR, get_db_path, init_db
from .repository import FreelanceRepository

STATIC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "static"))
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _safe_filename(name: str) -> str:
    base = os.path.basename(name or "attachment.bin")
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "attachment.bin"


class FreelanceRequestHandler(SimpleHTTPRequestHandler):
    repo: FreelanceRepository = None  # injected on class or server
    uploads_dir: str = UPLOADS_DIR

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress noisy access logs during automated test runs if requested
        if os.environ.get("FREELANCE_QUIET_LOGS") == "1":
            return
        super().log_message(format, *args)

    def _get_token(self) -> str:
        auth_hdr = self.headers.get("Authorization", "")
        if auth_hdr.startswith("Bearer "):
            return auth_hdr[7:].strip()
        parsed = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(parsed.query)
        return q.get("token", [""])[0]

    def _current_user(self) -> Optional[Dict[str, Any]]:
        token = self._get_token()
        return self.repo.get_user_by_token(token) if token else None

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        if length > MAX_UPLOAD_BYTES * 2:
            raise ValueError("Request payload too large.")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError("Invalid JSON request body.") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object.")
        return data

    def _send_json(self, status: int, data: Any) -> None:
        body = json.dumps(data, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message, "success": False})

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()

    def _serve_upload(self, rel_name: str) -> None:
        safe_name = os.path.basename(urllib.parse.unquote(rel_name))
        uploads_abs = os.path.abspath(self.uploads_dir)
        target = os.path.abspath(os.path.join(uploads_abs, safe_name))
        if os.path.commonpath([uploads_abs, target]) != uploads_abs or not os.path.isfile(target):
            self._send_error_json(404, "Uploaded file not found.")
            return
        mime, _ = mimetypes.guess_type(target)
        with open(target, "rb") as f:
            content = f.read()
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Content-Disposition", f'inline; filename="{safe_name}"')
        self.end_headers()
        self.wfile.write(content)

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path.startswith("/uploads/"):
            self._serve_upload(path[len("/uploads/"):])
            return

        if not path.startswith("/api/"):
            # SPA static file fallback
            candidate = os.path.abspath(os.path.join(STATIC_DIR, path.lstrip("/")))
            if path != "/" and os.path.commonpath([STATIC_DIR, candidate]) == STATIC_DIR and os.path.isfile(candidate):
                super().do_GET()
            else:
                self.path = "/index.html"
                super().do_GET()
            return

        try:
            self._handle_api_get(path, query)
        except PermissionError as exc:
            self._send_error_json(403, str(exc))
        except LookupError as exc:
            self._send_error_json(404, str(exc))
        except ValueError as exc:
            self._send_error_json(400, str(exc))
        except Exception as exc:
            self._send_error_json(500, f"Server error: {exc}")

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            self._handle_api_post(path)
        except PermissionError as exc:
            self._send_error_json(403, str(exc))
        except LookupError as exc:
            self._send_error_json(404, str(exc))
        except ValueError as exc:
            self._send_error_json(400, str(exc))
        except Exception as exc:
            self._send_error_json(500, f"Server error: {exc}")

    def do_PUT(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            user = self._require_user()
            if not user:
                return
            m = re.fullmatch(r"/api/gigs/(\d+)", path)
            if m:
                body = self._read_json_body()
                gig = self.repo.update_gig(user, int(m.group(1)), body)
                self._send_json(200, {"gig": gig})
                return
            self._send_error_json(404, "Endpoint not found.")
        except PermissionError as exc:
            self._send_error_json(403, str(exc))
        except LookupError as exc:
            self._send_error_json(404, str(exc))
        except ValueError as exc:
            self._send_error_json(400, str(exc))

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            user = self._require_user()
            if not user:
                return
            m = re.fullmatch(r"/api/gigs/(\d+)", path)
            if m:
                self.repo.delete_gig(user, int(m.group(1)))
                self._send_json(200, {"success": True})
                return
            self._send_error_json(404, "Endpoint not found.")
        except PermissionError as exc:
            self._send_error_json(403, str(exc))
        except LookupError as exc:
            self._send_error_json(404, str(exc))
        except ValueError as exc:
            self._send_error_json(400, str(exc))

    def _require_user(self) -> Optional[Dict[str, Any]]:
        user = self._current_user()
        if not user:
            self._send_error_json(401, "Authentication required. Please sign in first.")
            return None
        return user

    def _handle_api_get(self, path: str, query: Dict[str, list]) -> None:
        if path == "/api/health":
            self._send_json(200, {"status": "ok", "service": "GigBridge"})
            return

        if path == "/api/stats":
            self._send_json(200, {"stats": self.repo.get_stats()})
            return

        if path == "/api/auth/me":
            user = self._require_user()
            if user:
                self._send_json(200, {"user": user})
            return

        if path == "/api/gigs":
            status = query.get("status", [None])[0]
            category = query.get("category", [None])[0]
            search = query.get("search", [None])[0]
            mine = query.get("mine", [""])[0]
            assigned = query.get("assigned", [""])[0]
            user = self._current_user()
            posted_by_id = user["id"] if (mine == "1" and user) else None
            assigned_to_id = user["id"] if (assigned == "1" and user) else None
            gigs = self.repo.list_gigs(
                status=status,
                category=category,
                search=search,
                posted_by_id=posted_by_id,
                assigned_to_id=assigned_to_id,
            )
            self._send_json(200, {"gigs": gigs})
            return

        m_gig = re.fullmatch(r"/api/gigs/(\d+)", path)
        if m_gig:
            gig = self.repo.get_gig(int(m_gig.group(1)))
            if not gig:
                raise LookupError("Gig not found.")
            self._send_json(200, {"gig": gig})
            return

        if path == "/api/users":
            user = self._require_user()
            if not user:
                return
            role = query.get("role", [None])[0]
            self._send_json(200, {"users": self.repo.list_users(viewer_role=user["role"], role=role)})
            return

        if path == "/api/conversations":
            user = self._require_user()
            if not user:
                return
            scope = query.get("scope", ["mine"])[0]
            convs = self.repo.list_conversations(user, scope=scope)
            self._send_json(200, {"conversations": convs})
            return

        m_msg = re.fullmatch(r"/api/conversations/(\d+)/messages", path)
        if m_msg:
            user = self._require_user()
            if not user:
                return
            after_id = int(query.get("after_id", ["0"])[0] or 0)
            msgs = self.repo.list_messages(user, int(m_msg.group(1)), after_id=after_id)
            self._send_json(200, {"messages": msgs})
            return

        self._send_error_json(404, "Endpoint not found.")

    def _handle_api_post(self, path: str) -> None:
        if path == "/api/auth/register":
            body = self._read_json_body()
            result = self.repo.register_user(
                name=str(body.get("name", "")),
                email=str(body.get("email", "")),
                password=str(body.get("password", "")),
                role=str(body.get("role", "freelancer")),
                title=str(body.get("title", "")),
                skills=str(body.get("skills", "")),
                bio=str(body.get("bio", "")),
            )
            self._send_json(201, result)
            return

        if path == "/api/auth/login":
            body = self._read_json_body()
            result = self.repo.login_user(
                email=str(body.get("email", "")),
                password=str(body.get("password", "")),
            )
            self._send_json(200, result)
            return

        if path == "/api/auth/demo":
            body = self._read_json_body()
            result = self.repo.login_demo_role(str(body.get("role", "")))
            self._send_json(200, result)
            return

        if path == "/api/auth/logout":
            self.repo.logout_token(self._get_token())
            self._send_json(200, {"success": True})
            return

        user = self._require_user()
        if not user:
            return

        if path == "/api/upload":
            body = self._read_json_body()
            filename = _safe_filename(str(body.get("filename", "file.txt")))
            b64 = str(body.get("content_base64", ""))
            if "," in b64 and b64.startswith("data:"):
                b64 = b64.split(",", 1)[1]
            if not b64:
                raise ValueError("Missing file content.")
            try:
                raw = base64.b64decode(b64, validate=True)
            except Exception as exc:
                raise ValueError("Invalid base64 file content.") from exc
            if len(raw) > MAX_UPLOAD_BYTES:
                raise ValueError("File exceeds 10 MB upload limit.")

            os.makedirs(self.uploads_dir, exist_ok=True)
            stored_name = f"{secrets.token_hex(8)}_{filename}"
            dest = os.path.join(self.uploads_dir, stored_name)
            with open(dest, "wb") as f:
                f.write(raw)
            self._send_json(
                201,
                {
                    "attachment_name": filename,
                    "attachment_path": f"/uploads/{stored_name}",
                    "size": len(raw),
                },
            )
            return

        if path == "/api/gigs":
            body = self._read_json_body()
            gig = self.repo.create_gig(user, body)
            self._send_json(201, {"gig": gig})
            return

        m_accept = re.fullmatch(r"/api/gigs/(\d+)/accept", path)
        if m_accept:
            gig = self.repo.accept_gig(user, int(m_accept.group(1)))
            self._send_json(200, {"gig": gig})
            return

        m_complete = re.fullmatch(r"/api/gigs/(\d+)/complete", path)
        if m_complete:
            body = self._read_json_body()
            gig = self.repo.complete_gig(
                user,
                int(m_complete.group(1)),
                submission_notes=str(body.get("submission_notes", "")),
                submission_url=str(body.get("submission_url", "")),
                submission_file_name=str(body.get("submission_file_name", "")),
                submission_file_path=str(body.get("submission_file_path", "")),
            )
            self._send_json(200, {"gig": gig})
            return

        m_review = re.fullmatch(r"/api/gigs/(\d+)/review", path)
        if m_review:
            body = self._read_json_body()
            gig = self.repo.review_gig(
                user,
                int(m_review.group(1)),
                decision=str(body.get("decision", "")),
                note=str(body.get("note", "")),
            )
            self._send_json(200, {"gig": gig})
            return

        if path == "/api/conversations":
            body = self._read_json_body()
            target_id = int(body.get("target_user_id", 0))
            gig_id = int(body["gig_id"]) if body.get("gig_id") is not None else None
            conv = self.repo.start_or_get_conversation(user, target_id, gig_id=gig_id)
            self._send_json(201, {"conversation": conv})
            return

        m_send = re.fullmatch(r"/api/conversations/(\d+)/messages", path)
        if m_send:
            body = self._read_json_body()
            msg = self.repo.send_message(
                user,
                int(m_send.group(1)),
                content=str(body.get("content", "")),
                attachment_name=str(body.get("attachment_name", "")),
                attachment_path=str(body.get("attachment_path", "")),
            )
            self._send_json(201, {"message": msg})
            return

        self._send_error_json(404, "Endpoint not found.")


def create_server(host: str = "127.0.0.1", port: int = 8000, db_path: Optional[str] = None, uploads_dir: Optional[str] = None) -> ThreadingHTTPServer:
    resolved_db = init_db(db_path or get_db_path(), seed=True)
    repo = FreelanceRepository(resolved_db)

    class BoundHandler(FreelanceRequestHandler):
        pass

    BoundHandler.repo = repo
    BoundHandler.uploads_dir = uploads_dir or UPLOADS_DIR
    return ThreadingHTTPServer((host, port), BoundHandler)
