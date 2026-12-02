"""
Multi-threaded HTTP Server providing JSON REST APIs and Static Asset Serving for Telecalling & CRM.
Supports Authentication, Lead Assignment, One-Tap Calling status, and Follow-up scheduling.
"""
import os
import sys
import gzip
import json
import mimetypes
import urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from typing import Dict, Any, Optional
from datetime import datetime

from .database import get_db_path, reset_database, init_db, is_turso_configured
from .repository import CRMRepository

STATIC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "static"))
SimpleHTTPRequestHandler.extensions_map['.apk'] = 'application/vnd.android.package-archive'


class CRMRequestHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    repo: CRMRepository = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def _accepts_gzip(self) -> bool:
        return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()

    def _get_current_user(self) -> Optional[Dict[str, Any]]:
        """Extract user from Authorization header or query parameter."""
        auth_hdr = self.headers.get("Authorization", "")
        token = ""
        if auth_hdr.startswith("Bearer "):
            token = auth_hdr[7:].strip()
        if not token:
            parsed = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(parsed.query)
            token = q.get("token", [""])[0]

        if token:
            return self.repo.get_user_by_token(token)
        return None

    def _send_bytes(self, status: int, content_type: str, body: bytes, extra_headers: Optional[Dict[str, str]] = None):
        use_gzip = len(body) > 512 and self._accepts_gzip()
        payload = gzip.compress(body, compresslevel=5) if use_gzip else body

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, status: int, data: Any):
        body = json.dumps(data, default=str, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body, {"Cache-Control": "no-store"})

    def _send_error_json(self, status: int, message: str):
        self._send_json(status, {"error": message, "success": False})

    def _send_csv(self, filename: str, csv_content: str):
        body = csv_content.encode("utf-8")
        self._send_bytes(
            200,
            "text/csv; charset=utf-8",
            body,
            {"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    def _serve_static_fast(self, path: str):
        """Serve static HTML/CSS/JS with gzip compression and optimal cache headers."""
        rel_path = self.path.split("?", 1)[0].lstrip("/")
        file_path = os.path.abspath(os.path.join(STATIC_DIR, rel_path))
        if not file_path.startswith(STATIC_DIR) or not os.path.isfile(file_path):
            return super().do_GET()

        ext = os.path.splitext(file_path)[1].lower()
        if ext in (".html", ".css", ".js", ".svg"):
            ctype, _ = mimetypes.guess_type(file_path)
            if not ctype:
                ctype = "application/octet-stream"
            if ext in (".html", ".css", ".js"):
                ctype = f"{ctype}; charset=utf-8"
            cache_hdr = "no-cache" if ext == ".html" else "public, max-age=3600"
            with open(file_path, "rb") as f:
                data = f.read()
            return self._send_bytes(200, ctype, data, {"Cache-Control": cache_hdr})

        return super().do_GET()

    def _read_json_body(self) -> Dict[str, Any]:
        content_len = int(self.headers.get("Content-Length", 0))
        if content_len == 0:
            return {}
        raw = self.rfile.read(content_len).decode("utf-8")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()

    # =========================================================================
    # GET REQUESTS
    # =========================================================================
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        q = {k: v[0] for k, v in query.items()}

        if not path.startswith("/api/"):
            # Support both /squarefeet-crm.apk and /telecall-crm.apk
            if path in ("/squarefeet-crm.apk", "/telecall-crm.apk"):
                for apk_name in ("squarefeet-crm.apk", "telecall-crm.apk"):
                    if os.path.exists(os.path.join(STATIC_DIR, apk_name)):
                        self.path = "/" + apk_name
                        break
            local_path = os.path.join(STATIC_DIR, self.path.split("?", 1)[0].lstrip("/"))
            if (not os.path.exists(local_path) or os.path.isdir(local_path)) and "." not in path:
                self.path = "/index.html"
            return self._serve_static_fast(path)

        try:
            # HEALTHCHECK (For Docker & Cloud Platforms - skip auth DB check)
            if path in ("/api/health", "/health"):
                return self._send_json(200, {"status": "ok", "service": "squarefeet-crm"})

            current_user = self._get_current_user()

            # AUTH: Check current user session
            if path == "/api/auth/me":
                if not current_user:
                    return self._send_json(200, {"authenticated": False, "user": None})
                return self._send_json(200, {"authenticated": True, "user": current_user})

            # TELECALLING: Combined single-roundtrip bootstrap
            if path == "/api/telecalling/bootstrap":
                if q.get("with_auth") == "1" and not current_user:
                    return self._send_json(200, {"authenticated": False, "user": None})
                agent_id = None
                include_agents = True
                if current_user and current_user.get("role") == "agent":
                    agent_id = current_user["id"]
                    include_agents = False
                elif q.get("agent_id"):
                    agent_id = int(q["agent_id"])
                data = self.repo.get_telecalling_bootstrap(agent_id=agent_id, include_agents=include_agents)
                data["authenticated"] = bool(current_user)
                data["user"] = current_user
                return self._send_json(200, data)

            # AGENTS LIST
            if path == "/api/agents":
                agents = self.repo.list_agents()
                return self._send_json(200, agents)

            # TELECALLING: Stats
            if path == "/api/telecalling/stats":
                agent_id = None
                if current_user and current_user.get("role") == "agent":
                    agent_id = current_user["id"]
                elif q.get("agent_id"):
                    agent_id = int(q["agent_id"])
                stats = self.repo.get_telecalling_stats(agent_id=agent_id)
                return self._send_json(200, stats)

            # TELECALLING: Leads
            if path in ("/api/telecalling/leads", "/api/leads"):
                agent_id = None
                if current_user and current_user.get("role") == "agent":
                    agent_id = current_user["id"]
                elif q.get("agent_id"):
                    agent_id = int(q["agent_id"])

                status = q.get("status")
                search = q.get("search")
                only_followups = q.get("only_followups", "").lower() in ("true", "1")
                leads = self.repo.list_leads(agent_id=agent_id, status=status, search=search, only_followups=only_followups)
                return self._send_json(200, leads)

            # TELECALLING: Follow-ups
            if path == "/api/telecalling/followups":
                agent_id = None
                if current_user and current_user.get("role") == "agent":
                    agent_id = current_user["id"]
                elif q.get("agent_id"):
                    agent_id = int(q["agent_id"])
                followups = self.repo.list_leads(agent_id=agent_id, only_followups=True)
                return self._send_json(200, followups)

            # DASHBOARD STATS
            if path == "/api/dashboard/stats":
                data = self.repo.get_dashboard_stats()
                return self._send_json(200, data)

            # EXPORTS & TEMPLATES
            if path in ("/api/telecalling/export", "/api/export/leads"):
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Administrator access required to export leads")
                csv_text = self.repo.export_csv("leads")
                filename = f"squarefeet_leads_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
                return self._send_csv(filename, csv_text)

            if path in ("/api/telecalling/template", "/api/export/template"):
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Administrator access required to download template")
                template_text = self.repo.get_sample_csv_template()
                return self._send_csv("squarefeet_leads_import_template.csv", template_text)

            if path.startswith("/api/export/"):
                entity = path.replace("/api/export/", "").strip()
                csv_text = self.repo.export_csv(entity)
                return self._send_csv(f"crm_{entity}_{os.getpid()}.csv", csv_text)

            # SPECIFIC LEAD
            if path.startswith("/api/leads/") or path.startswith("/api/telecalling/leads/"):
                lid = int(path.split("/")[-1])
                lead = self.repo.get_lead(lid)
                if not lead:
                    return self._send_error_json(404, "Lead not found")
                return self._send_json(200, lead)

            # COMPANIES
            if path == "/api/companies":
                data = self.repo.list_companies(search=q.get("search"))
                return self._send_json(200, data)
            
            if path.startswith("/api/companies/"):
                cid = int(path.split("/")[-1])
                comp = self.repo.get_company(cid)
                if not comp:
                    return self._send_error_json(404, "Company not found")
                return self._send_json(200, comp)

            # CONTACTS
            if path == "/api/contacts":
                cid = int(q.get("company_id")) if q.get("company_id") else None
                data = self.repo.list_contacts(search=q.get("search"), company_id=cid, status=q.get("status"))
                return self._send_json(200, data)

            if path.startswith("/api/contacts/"):
                cid = int(path.split("/")[-1])
                contact = self.repo.get_contact(cid)
                if not contact:
                    return self._send_error_json(404, "Contact not found")
                return self._send_json(200, contact)

            # DEALS & PIPELINE
            if path == "/api/deals/pipeline":
                summary = self.repo.get_pipeline_summary()
                return self._send_json(200, summary)

            if path == "/api/deals":
                cid = int(q.get("company_id")) if q.get("company_id") else None
                cnt_id = int(q.get("contact_id")) if q.get("contact_id") else None
                data = self.repo.list_deals(stage=q.get("stage"), company_id=cid, contact_id=cnt_id, search=q.get("search"))
                return self._send_json(200, data)

            if path.startswith("/api/deals/"):
                did = int(path.split("/")[-1])
                deal = self.repo.get_deal(did)
                if not deal:
                    return self._send_error_json(404, "Deal not found")
                return self._send_json(200, deal)

            # TASKS
            if path == "/api/tasks":
                data = self.repo.list_tasks(status=q.get("status"), priority=q.get("priority"))
                return self._send_json(200, data)

            if path.startswith("/api/tasks/"):
                tid = int(path.split("/")[-1])
                task = self.repo.get_task(tid)
                if not task:
                    return self._send_error_json(404, "Task not found")
                return self._send_json(200, task)

            # DUPLICATE CHECK
            if path in ("/api/telecalling/check-duplicate", "/api/leads/check-duplicate"):
                phone = q.get("phone", "")
                email = q.get("email", "")
                exclude_id = int(q["exclude_id"]) if q.get("exclude_id") else None
                dup = self.repo.find_duplicate_lead(phone=phone, email=email, exclude_id=exclude_id)
                if dup:
                    return self._send_json(200, {"duplicate": True, "lead": dup})
                return self._send_json(200, {"duplicate": False, "lead": None})

            # ACTIVITIES
            if path == "/api/activities":
                etype = q.get("entity_type")
                eid = int(q.get("entity_id")) if q.get("entity_id") else None
                limit = int(q.get("limit", 50))
                data = self.repo.list_activities(entity_type=etype, entity_id=eid, limit=limit)
                return self._send_json(200, data)

            return self._send_error_json(404, f"API endpoint not found: {path}")

        except Exception as e:
            return self._send_error_json(500, str(e))

    # =========================================================================
    # POST REQUESTS
    # =========================================================================
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_json_body()
        current_user = self._get_current_user()

        try:
            # AUTH: LOGIN
            if path == "/api/auth/login":
                username = body.get("username", "")
                password = body.get("password", "")
                if not username or not password:
                    return self._send_error_json(400, "Username and password required")
                res = self.repo.authenticate_user(username, password)
                if not res:
                    return self._send_error_json(401, "Invalid username or password")
                return self._send_json(200, {"success": True, "token": res["token"], "user": res["user"]})

            # AUTH: LOGOUT
            if path == "/api/auth/logout":
                auth_hdr = self.headers.get("Authorization", "")
                token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else body.get("token", "")
                self.repo.logout_user(token)
                return self._send_json(200, {"success": True})

            # AGENTS: Create Agent (Admin only)
            if path == "/api/agents":
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Admin authorization required to create agents")
                username = body.get("username", "").strip()
                password = body.get("password", "").strip()
                full_name = body.get("full_name", "").strip()
                if not username or not password or not full_name:
                    return self._send_error_json(400, "Username, password and full name required")
                aid = self.repo.create_agent(username, password, full_name)
                return self._send_json(201, {"success": True, "agent_id": aid})

            # TELECALLING: ONE-TAP CALL STATUS UPDATE
            if (path.startswith("/api/telecalling/leads/") or path.startswith("/api/leads/")) and path.endswith("/call-status"):
                parts = path.split("/")
                lid = int(parts[parts.index("leads") + 1])
                status = body.get("status", "Connected")
                followup_datetime = body.get("followup_datetime", "")
                notes = body.get("notes", "")
                agent_id = current_user["id"] if current_user else 0

                res = self.repo.update_call_status(lid, agent_id, status, followup_datetime=followup_datetime, notes=notes)
                return self._send_json(200, {"success": True, "data": res})

            if (path.startswith("/api/telecalling/leads/") or path.startswith("/api/leads/")) and path.endswith("/assign"):
                parts = path.split("/")
                lid = int(parts[parts.index("leads") + 1])
                agent_id = body.get("agent_id")
                ok = self.repo.assign_lead(lid, agent_id)
                return self._send_json(200, {"success": ok})

            # TELECALLING: AUTO-ASSIGN LEAD TO NEXT AVAILABLE AGENT
            if (path.startswith("/api/telecalling/leads/") or path.startswith("/api/leads/")) and path.endswith("/auto-assign"):
                parts = path.split("/")
                lid = int(parts[parts.index("leads") + 1])
                ag_id = self.repo.auto_assign_lead(lid)
                return self._send_json(200, {"success": True, "assigned_agent_id": ag_id})

            # LEADS: CREATE OR UPDATE LEAD (Admin or Agent)
            if path in ("/api/telecalling/leads", "/api/leads"):
                if body.get("id") and (body.get("action") == "update" or ("phone" in body and "email" in body)):
                    lid = int(body["id"])
                    try:
                        ok = self.repo.update_lead(lid, body, current_user=current_user)
                        return self._send_json(200, {"success": ok, "id": lid})
                    except ValueError as ve:
                        return self._send_error_json(409, str(ve))
                    except PermissionError as pe:
                        return self._send_error_json(403, str(pe))

                if not body.get("name"):
                    return self._send_error_json(400, "Lead name is required")
                if not body.get("phone"):
                    return self._send_error_json(400, "Mobile number is required")

                try:
                    new_id = self.repo.create_lead(body)
                    return self._send_json(201, {"id": new_id, "success": True})
                except ValueError as ve:
                    return self._send_error_json(409, str(ve))

            # IMPORT LEADS FROM EXCEL / CSV (Admin Only)
            if path in ("/api/telecalling/import", "/api/leads/import"):
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Administrator access required to import leads")
                csv_content = body.get("csv_content", "")
                default_agent_id = body.get("default_agent_id")
                if default_agent_id:
                    try:
                        default_agent_id = int(default_agent_id)
                    except (ValueError, TypeError):
                        default_agent_id = None
                res = self.repo.import_leads_csv(csv_content, default_agent_id=default_agent_id)
                return self._send_json(200, res)

            # CONVERT LEAD
            if path.startswith("/api/leads/") and path.endswith("/convert"):
                lid = int(path.split("/")[3])
                deal_title = body.get("deal_title")
                deal_stage = body.get("deal_stage", "Discovery")
                result = self.repo.convert_lead(lid, deal_title=deal_title, deal_stage=deal_stage)
                return self._send_json(200, {"success": True, "data": result})

            # RESET DATABASE / DELETE ALL DATA AND AGENTS (Admin only)
            if path in ("/api/database/reset", "/api/telecalling/reset-all-data", "/api/telecalling/reset-all", "/api/data/reset-all"):
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Administrator access required")
                counts = self.repo.delete_all_data_and_agents(preserve_admin_id=current_user.get("id"))
                return self._send_json(200, {"success": True, "message": "All CRM data and agents deleted successfully.", "details": counts})

            # DELETE ALL LEADS (Admin only)
            if path in ("/api/telecalling/leads/delete-all", "/api/telecalling/delete-all", "/api/leads/delete-all"):
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Administrator access required to delete all leads")
                count = self.repo.delete_all_leads()
                return self._send_json(200, {"success": True, "message": f"Successfully deleted {count} lead(s).", "count": count})

            # AGENTS: Delete Agent via POST (Admin only)
            if (path.startswith("/api/agents/") and path.endswith("/delete")) or (path == "/api/agents/delete"):
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Administrator access required to delete agents")
                parts = [p for p in path.split("/") if p]
                aid = int(body.get("id")) if path == "/api/agents/delete" else int(parts[parts.index("agents") + 1])
                ok = self.repo.delete_agent(aid)
                if ok:
                    return self._send_json(200, {"success": True, "message": "Agent deleted successfully"})
                return self._send_error_json(404, "Agent not found or cannot be deleted")

            # LEADS: Delete Lead via POST (Admin only)
            if (path.startswith("/api/telecalling/leads/") or path.startswith("/api/leads/")) and path.endswith("/delete"):
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Administrator access required to delete leads")
                parts = [p for p in path.split("/") if p]
                lid = int(parts[parts.index("leads") + 1])
                ok = self.repo.delete_lead(lid)
                if ok:
                    return self._send_json(200, {"success": True, "message": "Lead deleted successfully"})
                return self._send_error_json(404, "Lead not found")

            # COMPANIES
            if path == "/api/companies":
                if not body.get("name"):
                    return self._send_error_json(400, "Company name is required")
                new_id = self.repo.create_company(body)
                return self._send_json(201, {"id": new_id, "success": True})

            # CONTACTS
            if path == "/api/contacts":
                if not body.get("first_name"):
                    return self._send_error_json(400, "First name is required")
                new_id = self.repo.create_contact(body)
                return self._send_json(201, {"id": new_id, "success": True})

            # DEALS
            if path == "/api/deals":
                if not body.get("title"):
                    return self._send_error_json(400, "Deal title is required")
                new_id = self.repo.create_deal(body)
                return self._send_json(201, {"id": new_id, "success": True})

            # TASKS
            if path == "/api/tasks":
                if not body.get("title"):
                    return self._send_error_json(400, "Task title is required")
                new_id = self.repo.create_task(body)
                return self._send_json(201, {"id": new_id, "success": True})

            # TOGGLE TASK
            if path.startswith("/api/tasks/") and path.endswith("/toggle"):
                tid = int(path.split("/")[3])
                res = self.repo.toggle_task(tid)
                return self._send_json(200, {"success": True, "data": res})

            # ACTIVITIES
            if path == "/api/activities":
                aid = self.repo.log_activity(
                    body.get("entity_type", "lead"),
                    int(body.get("entity_id", 0)),
                    body.get("activity_type", "note"),
                    body.get("summary", ""),
                    body.get("details", "")
                )
                return self._send_json(201, {"id": aid, "success": True})

            return self._send_error_json(404, f"API endpoint not found: {path}")

        except Exception as e:
            return self._send_error_json(500, str(e))

    # =========================================================================
    # PUT REQUESTS
    # =========================================================================
    def do_PUT(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_json_body()

        current_user = self._get_current_user()

        try:
            # LEADS UPDATE (Supports /api/telecalling/leads/<id>, /api/leads/<id>, /api/telecalling/leads, /api/leads)
            clean_path = path.rstrip("/")
            if clean_path in ("/api/leads", "/api/telecalling/leads") or clean_path.startswith("/api/leads/") or clean_path.startswith("/api/telecalling/leads/"):
                parts = clean_path.split("/")
                lid = None
                if len(parts) >= 3 and parts[-1].isdigit():
                    lid = int(parts[-1])
                elif body.get("id"):
                    lid = int(body["id"])
                elif body.get("lead_id"):
                    lid = int(body["lead_id"])

                if not lid:
                    return self._send_error_json(400, "Lead ID is required for update")

                ok = self.repo.update_lead(lid, body, current_user=current_user)
                return self._send_json(200, {"success": ok, "id": lid})

            if path.startswith("/api/deals/") and path.endswith("/stage"):
                did = int(path.split("/")[3])
                ok = self.repo.update_deal_stage(did, body.get("stage"))
                return self._send_json(200, {"success": ok})

            if path.startswith("/api/deals/"):
                did = int(path.split("/")[-1])
                ok = self.repo.update_deal(did, body)
                return self._send_json(200, {"success": ok})

            if path.startswith("/api/contacts/"):
                cid = int(path.split("/")[-1])
                ok = self.repo.update_contact(cid, body)
                return self._send_json(200, {"success": ok})

            if path.startswith("/api/companies/"):
                cid = int(path.split("/")[-1])
                ok = self.repo.update_company(cid, body)
                return self._send_json(200, {"success": ok})

            if path.startswith("/api/tasks/"):
                tid = int(path.split("/")[-1])
                ok = self.repo.update_task(tid, body)
                return self._send_json(200, {"success": ok})

            return self._send_error_json(404, f"API endpoint not found: {path}")

        except PermissionError as pe:
            return self._send_error_json(403, str(pe))
        except ValueError as ve:
            return self._send_error_json(409, str(ve))
        except Exception as e:
            return self._send_error_json(500, str(e))

    # =========================================================================
    # DELETE REQUESTS
    # =========================================================================
    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            # DELETE ALL DATA AND AGENTS (Admin only)
            if path in ("/api/telecalling/data", "/api/data", "/api/database/reset", "/api/data/reset-all"):
                current_user = self._get_current_user()
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Admin authorization required to reset CRM data")
                counts = self.repo.delete_all_data_and_agents(preserve_admin_id=current_user.get("id"))
                return self._send_json(200, {"success": True, "message": "All CRM data and agents deleted successfully.", "details": counts})

            # DELETE ALL LEADS (Admin only)
            if path in ("/api/telecalling/leads", "/api/leads", "/api/telecalling/leads/all", "/api/leads/all"):
                current_user = self._get_current_user()
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Admin authorization required to delete all leads")
                count = self.repo.delete_all_leads()
                return self._send_json(200, {"success": True, "message": f"Successfully deleted {count} lead(s).", "count": count})

            # DELETE AGENT (Admin only)
            if path.startswith("/api/agents/"):
                current_user = self._get_current_user()
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Admin authorization required to delete agents")
                parts = [p for p in path.split("/") if p]
                aid = int(parts[-1])
                ok = self.repo.delete_agent(aid)
                if ok:
                    return self._send_json(200, {"success": True, "message": "Agent deleted successfully"})
                return self._send_error_json(404, "Agent not found or cannot be deleted")

            # DELETE SINGLE LEAD (Admin only)
            if path.startswith("/api/telecalling/leads/") or path.startswith("/api/leads/"):
                current_user = self._get_current_user()
                if not current_user or current_user.get("role") != "admin":
                    return self._send_error_json(403, "Admin authorization required to delete leads")
                parts = [p for p in path.split("/") if p]
                lid = int(parts[-1])
                ok = self.repo.delete_lead(lid)
                if ok:
                    return self._send_json(200, {"success": True, "message": "Lead deleted successfully"})
                return self._send_error_json(404, "Lead not found")

            if path.startswith("/api/deals/"):
                did = int(path.split("/")[-1])
                ok = self.repo.delete_deal(did)
                return self._send_json(200, {"success": ok})

            if path.startswith("/api/companies/"):
                cid = int(path.split("/")[-1])
                ok = self.repo.delete_company(cid)
                return self._send_json(200, {"success": ok})

            if path.startswith("/api/contacts/"):
                cid = int(path.split("/")[-1])
                ok = self.repo.delete_contact(cid)
                return self._send_json(200, {"success": ok})

            if path.startswith("/api/tasks/"):
                tid = int(path.split("/")[-1])
                ok = self.repo.delete_task(tid)
                return self._send_json(200, {"success": ok})

            return self._send_error_json(404, f"API endpoint not found: {path}")

        except Exception as e:
            return self._send_error_json(500, str(e))


def run_server(host: str = "127.0.0.1", port: int = 8050, db_path: str = None) -> ThreadingHTTPServer:
    if db_path is None and not is_turso_configured():
        db_path = get_db_path()
    
    init_db(db_path, seed_if_empty=True)
    CRMRequestHandler.repo = CRMRepository(db_path)

    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer((host, port), CRMRequestHandler)
    return server
