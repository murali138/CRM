"""
Data access repository implementing Telecalling CRM, authentication, lead assignment,
one-tap call status tracking, follow-ups, and full CRM operations.
"""
import os
import io
import csv
import time
import uuid
import sqlite3
import threading
from typing import Dict, List, Any, Optional
from datetime import datetime

from .database import get_db, hash_password, get_db_path, is_turso_configured, is_test_db

ALL_STAGES = [
    "Discovery",
    "Demo / Meeting",
    "Proposal Sent",
    "Negotiation",
    "Closed Won",
    "Closed Lost"
]

CALL_STATUSES = ["New", "Connected", "Interested", "Not Interested"]

def normalize_phone_digits(phone: str) -> str:
    """Extract numeric digits from a phone number string for duplicate matching.
    Returns the last 10 digits if available to properly match variations like +91 9876543210 and 9876543210.
    """
    if not phone:
        return ""
    digits = "".join(c for c in str(phone) if c.isdigit())
    if len(digits) >= 10:
        return digits[-10:]
    return digits

class CRMRepository:
    _SESSION_CACHE_TTL = 60.0

    def __init__(self, db_path: str = None):
        self.db_path = db_path
        self._token_cache: Dict[str, tuple] = {}
        self._cache_lock = threading.Lock()

    def _cache_token(self, token: str, user: Dict[str, Any]) -> None:
        if not token or not user:
            return
        with self._cache_lock:
            self._token_cache[token.strip()] = (time.monotonic() + self._SESSION_CACHE_TTL, dict(user))

    def _invalidate_token(self, token: str = None, user_id: int = None, clear_non_admin: bool = False) -> None:
        with self._cache_lock:
            if token:
                self._token_cache.pop(token.strip(), None)
            if user_id is not None:
                keys = [k for k, (_, u) in self._token_cache.items() if u.get("id") == user_id]
                for k in keys:
                    self._token_cache.pop(k, None)
            if clear_non_admin:
                keys = [k for k, (_, u) in self._token_cache.items() if u.get("role") != "admin"]
                for k in keys:
                    self._token_cache.pop(k, None)

    # ==========================================
    # AUTHENTICATION & USERS
    # ==========================================
    def authenticate_user(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        """Verify username and password, create session token, and return user info."""
        pwd_hash = hash_password(password)
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, username, full_name, role 
                FROM users 
                WHERE LOWER(username) = LOWER(?) AND password_hash = ?
            """, (username.strip(), pwd_hash))
            row = cursor.fetchone()
            if not row:
                return None

            user = dict(row)
            token = uuid.uuid4().hex
            cursor.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user["id"]))
            self._cache_token(token, user)
            return {
                "token": token,
                "user": user
            }

    def get_user_by_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Retrieve user profile by active session token (with short TTL memory cache)."""
        if not token:
            return None
        clean_tok = token.strip()
        now = time.monotonic()
        with self._cache_lock:
            cached = self._token_cache.get(clean_tok)
            if cached and cached[0] > now:
                return dict(cached[1])
            elif cached:
                self._token_cache.pop(clean_tok, None)

        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT u.id, u.username, u.full_name, u.role
                FROM sessions s
                JOIN users u ON s.user_id = u.id
                WHERE s.token = ?
            """, (clean_tok,))
            row = cursor.fetchone()
            if row:
                user = dict(row)
                self._cache_token(clean_tok, user)
                return dict(user)
            return None

    def logout_user(self, token: str) -> bool:
        """Invalidate session token."""
        if not token:
            return False
        clean_tok = token.strip()
        self._invalidate_token(token=clean_tok)
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM sessions WHERE token = ?", (clean_tok,))
            return cursor.rowcount > 0

    def list_agents(self) -> List[Dict[str, Any]]:
        """List all users with the 'agent' role."""
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT u.id, u.username, u.full_name, u.role, u.created_at,
                       (SELECT COUNT(*) FROM leads WHERE assigned_agent_id = u.id) as assigned_leads_count,
                       (SELECT COUNT(*) FROM leads WHERE assigned_agent_id = u.id AND status = 'Interested') as interested_count,
                       (SELECT COALESCE(SUM(call_count), 0) FROM leads WHERE assigned_agent_id = u.id) as total_calls_made
                FROM users u
                WHERE u.role = 'agent'
                ORDER BY u.full_name ASC
            """)
            return [dict(r) for r in cursor.fetchall()]

    def create_agent(self, username: str, password: str, full_name: str) -> int:
        """Create a new agent login account."""
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO users (username, password_hash, full_name, role)
                VALUES (?, ?, ?, 'agent')
            """, (username.strip(), hash_password(password), full_name.strip()))
            return cursor.lastrowid

    def delete_agent(self, agent_id: int) -> bool:
        """Delete an agent login account. Unassigns any leads assigned to this agent and removes user sessions."""
        try:
            aid = int(agent_id)
        except (ValueError, TypeError):
            return False
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT role FROM users WHERE id = ?", (aid,))
            row = cursor.fetchone()
            if not row or row["role"] != "agent":
                return False
            if hasattr(conn, "execute_batch"):
                conn.execute_batch([
                    ("UPDATE leads SET assigned_agent_id = NULL WHERE assigned_agent_id = ?", (aid,)),
                    ("DELETE FROM sessions WHERE user_id = ?", (aid,)),
                    ("DELETE FROM users WHERE id = ?", (aid,)),
                ])
                ok = True
            else:
                cursor.execute("UPDATE leads SET assigned_agent_id = NULL WHERE assigned_agent_id = ?", (aid,))
                cursor.execute("DELETE FROM sessions WHERE user_id = ?", (aid,))
                cursor.execute("DELETE FROM users WHERE id = ?", (aid,))
                ok = cursor.rowcount > 0
        if ok:
            self._invalidate_token(user_id=aid)
            self.save_local_backup()
        return ok

    # ==========================================
    # TELECALLING LEADS (ONE-TAP CALLING & STATUS)
    # ==========================================
    def get_next_auto_assigned_agent_id(self, conn: Optional[sqlite3.Connection] = None) -> Optional[int]:
        """Find the active agent with the lowest assigned lead count for balanced auto-assignment."""
        def _query(c):
            cursor = c.cursor()
            cursor.execute("""
                SELECT u.id, COUNT(l.id) as lead_count
                FROM users u
                LEFT JOIN leads l ON l.assigned_agent_id = u.id
                WHERE u.role = 'agent'
                GROUP BY u.id
                ORDER BY lead_count ASC, u.id ASC
                LIMIT 1
            """)
            row = cursor.fetchone()
            return row["id"] if row else None

        if conn is not None:
            return _query(conn)
        with get_db(self.db_path) as c:
            return _query(c)

    def auto_assign_lead(self, lead_id: int) -> Optional[int]:
        """Auto-assign an existing lead to the least-busy active agent."""
        with get_db(self.db_path) as conn:
            agent_id = self.get_next_auto_assigned_agent_id(conn=conn)
            if agent_id:
                cursor = conn.cursor()
                cursor.execute("UPDATE leads SET assigned_agent_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (agent_id, lead_id))
                cursor.execute("SELECT full_name FROM users WHERE id = ?", (agent_id,))
                ag = cursor.fetchone()
                ag_name = ag["full_name"] if ag else f"Agent #{agent_id}"
                self.log_activity("lead", lead_id, "note", f"Lead auto-assigned to {ag_name}", conn=conn)
            return agent_id

    def find_duplicate_lead(self, phone: str = "", email: str = "", exclude_id: int = None, conn: Optional[sqlite3.Connection] = None) -> Optional[Dict[str, Any]]:
        """Check if a lead already exists with matching phone number or email."""
        clean_phone = normalize_phone_digits(phone)
        clean_email = email.strip().lower() if email else ""

        if not clean_phone and not clean_email:
            return None

        def _do_find(c):
            cursor = c.cursor()
            query = "SELECT id, name, phone, email, status, assigned_agent_id FROM leads"
            params = []
            if exclude_id:
                query += " WHERE id != ?"
                params.append(exclude_id)
            cursor.execute(query, params)
            rows = cursor.fetchall()
            for r in rows:
                r_dict = dict(r)
                if clean_phone:
                    lead_digits = normalize_phone_digits(r_dict.get("phone", ""))
                    if lead_digits and lead_digits == clean_phone:
                        return r_dict
                if clean_email and r_dict.get("email"):
                    if r_dict["email"].strip().lower() == clean_email:
                        return r_dict
            return None

        if conn is not None:
            return _do_find(conn)
        with get_db(self.db_path) as c:
            return _do_find(c)

    def create_lead(self, data: Dict[str, Any]) -> int:
        """Create or enter a new lead with mobile number, email ID, and optional agent assignment.
        If agent is not manually assigned, automatically assign to the agent with the lowest workload.
        Checks and prevents duplicate lead entry based on phone number and email.
        """
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            name = data.get("name", "").strip()
            phone = data.get("phone", "").strip()
            email = data.get("email", "").strip()
            clean_phone = normalize_phone_digits(phone)
            clean_email = email.lower() if email else ""

            company = data.get("company", "").strip()
            assigned_agent_id = data.get("assigned_agent_id")
            if assigned_agent_id:
                try:
                    assigned_agent_id = int(assigned_agent_id)
                except (ValueError, TypeError):
                    assigned_agent_id = None
            else:
                assigned_agent_id = None

            auto_assigned = False
            ag_name = ""

            if hasattr(conn, "execute_batch"):
                queries = [("SELECT id, name, phone, email, status, assigned_agent_id FROM leads", None)]
                if not assigned_agent_id:
                    queries.append((
                        """SELECT u.id, u.full_name, COUNT(l.id) as lead_count
                           FROM users u
                           LEFT JOIN leads l ON l.assigned_agent_id = u.id
                           WHERE u.role = 'agent'
                           GROUP BY u.id
                           ORDER BY lead_count ASC, u.id ASC
                           LIMIT 1""",
                        None
                    ))
                batch_res = conn.execute_batch(queries)
                if clean_phone or clean_email:
                    for r in batch_res[0]:
                        if clean_phone and normalize_phone_digits(r.get("phone", "")) == clean_phone:
                            dup_phone = r.get("phone") or "N/A"
                            raise ValueError(f"Duplicate lead detected: A lead with this mobile number/email already exists (Lead #{r['id']}: '{r['name']}', Phone: {dup_phone}).")
                        if clean_email and r.get("email") and r["email"].strip().lower() == clean_email:
                            dup_phone = r.get("phone") or "N/A"
                            raise ValueError(f"Duplicate lead detected: A lead with this mobile number/email already exists (Lead #{r['id']}: '{r['name']}', Phone: {dup_phone}).")
                if not assigned_agent_id and len(batch_res) > 1 and batch_res[1]:
                    assigned_agent_id = batch_res[1][0]["id"]
                    ag_name = batch_res[1][0]["full_name"] or f"Agent #{assigned_agent_id}"
                    auto_assigned = True
            else:
                # DUPLICATE CHECK: Prevent creating a duplicate lead
                dup = self.find_duplicate_lead(phone=phone, email=email, conn=conn)
                if dup:
                    dup_phone = dup.get("phone") or "N/A"
                    raise ValueError(f"Duplicate lead detected: A lead with this mobile number/email already exists (Lead #{dup['id']}: '{dup['name']}', Phone: {dup_phone}).")

                # AUTO-ASSIGNMENT: If not manually assigned, auto-assign to the agent with fewest leads
                if not assigned_agent_id:
                    assigned_agent_id = self.get_next_auto_assigned_agent_id(conn=conn)
                    if assigned_agent_id:
                        auto_assigned = True

            status = data.get("status", "New")
            followup_datetime = data.get("followup_datetime", "").strip()
            notes = data.get("notes", "").strip()
            source = data.get("source", "Manual Entry")
            priority = data.get("priority", "Medium")
            value = float(data.get("value") or 0.0)

            cursor.execute("""
                INSERT INTO leads (name, phone, email, company, assigned_agent_id, status, followup_datetime, notes, source, priority, value)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (name, phone, email, company, assigned_agent_id, status, followup_datetime, notes, source, priority, value))
            lid = cursor.lastrowid

            # Log initial activity
            if auto_assigned and assigned_agent_id:
                if not ag_name:
                    cursor.execute("SELECT full_name FROM users WHERE id = ?", (assigned_agent_id,))
                    ag_row = cursor.fetchone()
                    ag_name = ag_row["full_name"] if ag_row else f"Agent #{assigned_agent_id}"
                self.log_activity("lead", lid, "note", f"Lead entered: {name} (Auto-assigned to {ag_name})", conn=conn)
            else:
                self.log_activity("lead", lid, "note", f"Lead entered: {name} (Phone: {phone})", conn=conn)
            self.save_local_backup()
            return lid

    def list_leads(self, agent_id: int = None, status: str = None, search: str = None, only_followups: bool = False) -> List[Dict[str, Any]]:
        """List leads, optionally filtered by assigned agent or follow-up status."""
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            query = """
                SELECT l.*, 
                       u.full_name as assigned_agent_name,
                       u.username as assigned_agent_username
                FROM leads l
                LEFT JOIN users u ON l.assigned_agent_id = u.id
                WHERE 1=1
            """
            params = []
            if agent_id is not None:
                query += " AND l.assigned_agent_id = ?"
                params.append(agent_id)
            if status:
                query += " AND l.status = ?"
                params.append(status)
            if only_followups:
                query += " AND l.followup_datetime != '' AND l.followup_datetime IS NOT NULL"
            if search:
                query += " AND (l.name LIKE ? OR l.phone LIKE ? OR l.email LIKE ? OR l.company LIKE ?)"
                term = f"%{search}%"
                params.extend([term, term, term, term])

            if only_followups:
                query += " ORDER BY l.followup_datetime ASC"
            else:
                query += " ORDER BY l.created_at DESC"

            cursor.execute(query, params)
            return [dict(r) for r in cursor.fetchall()]

    def get_lead(self, lead_id: int) -> Optional[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT l.*, 
                       u.full_name as assigned_agent_name,
                       u.username as assigned_agent_username
                FROM leads l
                LEFT JOIN users u ON l.assigned_agent_id = u.id
                WHERE l.id = ?
            """, (lead_id,))
            row = cursor.fetchone()
            if not row:
                return None
            data = dict(row)
            cursor.execute("SELECT * FROM activities WHERE entity_type = 'lead' AND entity_id = ? ORDER BY created_at DESC", (lead_id,))
            data["activities"] = [dict(a) for a in cursor.fetchall()]
            return data

    def update_call_status(self, lead_id: int, agent_id: int, status: str, followup_datetime: str = "", notes: str = "") -> Dict[str, Any]:
        """Update lead after agent phone call: status, follow-up date/time, notes, call counter."""
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name, notes, call_count, followup_datetime FROM leads WHERE id = ?", (lead_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("Lead not found")

            lead_name = row["name"]
            current_count = row["call_count"] or 0
            new_count = current_count + 1

            # Append note if provided
            existing_notes = row["notes"] or ""
            timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            if notes.strip():
                updated_notes = f"[{timestamp_str} - {status}]: {notes.strip()}\n{existing_notes}".strip()
            else:
                updated_notes = existing_notes

            clean_followup = followup_datetime.strip()
            clean_notes = notes.strip()
            activity_summary = f"Call completed: {status}"
            if clean_followup:
                activity_summary += f" (Follow-up: {clean_followup})"

            if hasattr(conn, "execute_batch"):
                batch = [
                    (
                        """UPDATE leads
                           SET status = ?, followup_datetime = ?, notes = ?, call_count = ?,
                               last_called_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                           WHERE id = ?""",
                        (status, clean_followup, updated_notes, new_count, lead_id)
                    ),
                    (
                        "INSERT INTO activities (entity_type, entity_id, activity_type, summary, details) VALUES (?, ?, ?, ?, ?)",
                        ("lead", lead_id, "call", activity_summary, clean_notes)
                    )
                ]
                if clean_followup:
                    due_date = clean_followup.split(" ")[0].split("T")[0]
                    batch.append((
                        """INSERT INTO tasks (title, due_date, priority, status, entity_type, entity_id, notes)
                           VALUES (?, ?, 'High', 'Pending', 'lead', ?, ?)""",
                        (f"Follow-up call with {lead_name}", due_date, lead_id, f"Scheduled for {clean_followup}: {clean_notes}")
                    ))
                conn.execute_batch(batch)
            else:
                cursor.execute("""
                    UPDATE leads
                    SET status = ?, 
                        followup_datetime = ?, 
                        notes = ?, 
                        call_count = ?, 
                        last_called_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (status, clean_followup, updated_notes, new_count, lead_id))

                self.log_activity("lead", lead_id, "call", activity_summary, clean_notes, conn=conn)

                if clean_followup:
                    due_date = clean_followup.split(" ")[0].split("T")[0]
                    cursor.execute("""
                        INSERT INTO tasks (title, due_date, priority, status, entity_type, entity_id, notes)
                        VALUES (?, ?, 'High', 'Pending', 'lead', ?, ?)
                    """, (f"Follow-up call with {lead_name}", due_date, lead_id, f"Scheduled for {clean_followup}: {clean_notes}"))

            self.save_local_backup()
            return {
                "lead_id": lead_id,
                "status": status,
                "followup_datetime": clean_followup,
                "call_count": new_count
            }

    def assign_lead(self, lead_id: int, agent_id: Optional[int]) -> bool:
        """Assign or re-assign lead to an agent."""
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE leads 
                SET assigned_agent_id = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE id = ?
            """, (agent_id, lead_id))
            if cursor.rowcount > 0 and agent_id:
                cursor.execute("SELECT full_name FROM users WHERE id = ?", (agent_id,))
                agent = cursor.fetchone()
                agent_name = agent["full_name"] if agent else f"Agent #{agent_id}"
                self.log_activity("lead", lead_id, "note", f"Lead assigned to {agent_name}", conn=conn)
            return cursor.rowcount > 0

    def update_lead(self, lead_id: int, data: Dict[str, Any], current_user: Optional[Dict[str, Any]] = None) -> bool:
        """Update lead details. Only Admin is permitted to alter lead name, phone, and email."""
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
            lead = cursor.fetchone()
            if not lead:
                raise ValueError("Lead not found")

            req_name = data.get("name", lead["name"]).strip()
            req_phone = data.get("phone", lead["phone"]).strip()
            req_email = data.get("email", lead["email"] or "").strip()
            curr_name = lead["name"].strip()
            curr_phone = lead["phone"].strip()
            curr_email = (lead["email"] or "").strip()

            is_changing_identity = (req_name != curr_name) or (req_phone != curr_phone) or (req_email != curr_email)
            if is_changing_identity:
                if current_user and current_user.get("role") != "admin":
                    raise PermissionError("Permission Denied: Only Admin is permitted to change lead name, phone, and email.")
                # Duplicate check excluding current lead
                dup = self.find_duplicate_lead(phone=req_phone, email=req_email, exclude_id=lead_id, conn=conn)
                if dup:
                    raise ValueError(f"Duplicate lead detected: Another lead already uses this contact (Lead #{dup['id']}: '{dup['name']}').")

            assigned_id = data.get("assigned_agent_id")
            if assigned_id:
                try:
                    assigned_id = int(assigned_id)
                except (ValueError, TypeError):
                    assigned_id = None
            else:
                if data.get("auto_assign"):
                    assigned_id = self.get_next_auto_assigned_agent_id(conn=conn)
                else:
                    assigned_id = lead["assigned_agent_id"]

            status = data.get("status", lead["status"])
            followup_datetime = data.get("followup_datetime", lead["followup_datetime"] or "").strip()
            notes = data.get("notes", lead["notes"] or "").strip()
            priority = data.get("priority", lead["priority"] or "Medium")
            value = float(data.get("value") or lead["value"] or 0.0)
            company = data.get("company", lead["company"] or "").strip()

            cursor.execute("""
                UPDATE leads
                SET name = ?, phone = ?, email = ?, company = ?, assigned_agent_id = ?,
                    status = ?, followup_datetime = ?, notes = ?, priority = ?, value = ?, 
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (req_name, req_phone, req_email, company, assigned_id, status, followup_datetime, notes, priority, value, lead_id))

            self.log_activity("lead", lead_id, "note", f"Lead details updated: {req_name}", conn=conn)
            ok = cursor.rowcount > 0
        if ok:
            self.save_local_backup()
        return ok

    def delete_lead(self, lead_id: int) -> bool:
        """Delete a single lead permanently and clean up any associated activity logs or tasks."""
        try:
            lid = int(lead_id)
        except (ValueError, TypeError):
            return False
        with get_db(self.db_path) as conn:
            if hasattr(conn, "execute_pipeline"):
                from .turso_db import to_hrana_arg
                arg = [to_hrana_arg(lid)]
                results = conn.execute_pipeline([
                    {"sql": "DELETE FROM activities WHERE entity_type = 'lead' AND entity_id = ?", "args": arg},
                    {"sql": "DELETE FROM tasks WHERE entity_type = 'lead' AND entity_id = ?", "args": arg},
                    {"sql": "DELETE FROM leads WHERE id = ?", "args": arg},
                ])
                ok = results[2].get("affected_row_count", 0) > 0
            else:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM activities WHERE entity_type = 'lead' AND entity_id = ?", (lid,))
                cursor.execute("DELETE FROM tasks WHERE entity_type = 'lead' AND entity_id = ?", (lid,))
                cursor.execute("DELETE FROM leads WHERE id = ?", (lid,))
                ok = cursor.rowcount > 0
        if ok:
            self.save_local_backup()
        return ok

    def delete_all_leads(self) -> int:
        """Permanently delete ALL leads, associated activity logs, and follow-up tasks.
        Updates the local backup file to reflect zero leads.
        """
        with get_db(self.db_path) as conn:
            if hasattr(conn, "execute_pipeline"):
                results = conn.execute_pipeline([
                    {"sql": "DELETE FROM activities WHERE entity_type = 'lead'", "args": []},
                    {"sql": "DELETE FROM tasks WHERE entity_type = 'lead'", "args": []},
                    {"sql": "DELETE FROM leads", "args": []},
                ])
                deleted_count = results[2].get("affected_row_count", 0)
            else:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM activities WHERE entity_type = 'lead'")
                cursor.execute("DELETE FROM tasks WHERE entity_type = 'lead'")
                cursor.execute("DELETE FROM leads")
                deleted_count = cursor.rowcount
        self.save_local_backup()
        return deleted_count

    def delete_all_data_and_agents(self, preserve_admin_id: Optional[int] = None) -> Dict[str, int]:
        """Permanently wipe ALL CRM leads, call activities, tasks, deals, contacts, companies,
        and remove all telecaller agent accounts.
        Preserves the super administrator account and active admin sessions.
        """
        counts = {}
        with get_db(self.db_path) as conn:
            if hasattr(conn, "execute_pipeline"):
                results = conn.execute_pipeline([
                    {"sql": "DELETE FROM activities", "args": []},
                    {"sql": "DELETE FROM tasks", "args": []},
                    {"sql": "DELETE FROM deals", "args": []},
                    {"sql": "DELETE FROM contacts", "args": []},
                    {"sql": "DELETE FROM companies", "args": []},
                    {"sql": "DELETE FROM leads", "args": []},
                    {"sql": "DELETE FROM sessions WHERE user_id NOT IN (SELECT id FROM users WHERE role = 'admin')", "args": []},
                    {"sql": "DELETE FROM users WHERE role != 'admin'", "args": []},
                ])
                counts["activities"] = results[0].get("affected_row_count", 0)
                counts["tasks"] = results[1].get("affected_row_count", 0)
                counts["deals"] = results[2].get("affected_row_count", 0)
                counts["contacts"] = results[3].get("affected_row_count", 0)
                counts["companies"] = results[4].get("affected_row_count", 0)
                counts["leads"] = results[5].get("affected_row_count", 0)
                counts["agents"] = results[7].get("affected_row_count", 0)
            else:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM activities")
                counts["activities"] = cursor.rowcount
                cursor.execute("DELETE FROM tasks")
                counts["tasks"] = cursor.rowcount
                cursor.execute("DELETE FROM deals")
                counts["deals"] = cursor.rowcount
                cursor.execute("DELETE FROM contacts")
                counts["contacts"] = cursor.rowcount
                cursor.execute("DELETE FROM companies")
                counts["companies"] = cursor.rowcount
                cursor.execute("DELETE FROM leads")
                counts["leads"] = cursor.rowcount
                # Invalidate agent login sessions
                cursor.execute("DELETE FROM sessions WHERE user_id NOT IN (SELECT id FROM users WHERE role = 'admin')")
                # Delete all telecalling agent accounts
                cursor.execute("DELETE FROM users WHERE role != 'admin'")
                counts["agents"] = cursor.rowcount

        self._invalidate_token(clear_non_admin=True)
        self.save_local_backup()
        return counts

    def convert_lead(self, lead_id: int, deal_title: str = None, deal_stage: str = "Discovery") -> Dict[str, Any]:
        """Convert a lead into an active Contact and an initial Deal."""
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
            lead = cursor.fetchone()
            if not lead:
                raise ValueError("Lead not found")
            
            lead_dict = dict(lead)
            name_parts = lead_dict["name"].strip().split(" ", 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ""

            # Check if company exists or create
            company_id = None
            if lead_dict["company"]:
                cursor.execute("SELECT id FROM companies WHERE LOWER(name) = LOWER(?)", (lead_dict["company"].strip(),))
                comp_row = cursor.fetchone()
                if comp_row:
                    company_id = comp_row[0]
                else:
                    cursor.execute("INSERT INTO companies (name, phone, email) VALUES (?, ?, ?)",
                                   (lead_dict["company"].strip(), lead_dict["phone"], lead_dict["email"]))
                    company_id = cursor.lastrowid

            # Create Contact
            cursor.execute("""
                INSERT INTO contacts (first_name, last_name, company_id, email, phone, title, status, notes)
                VALUES (?, ?, ?, ?, ?, ?, 'Active', ?)
            """, (first_name, last_name, company_id, lead_dict["email"], lead_dict["phone"], "Lead Contact", lead_dict["notes"]))
            contact_id = cursor.lastrowid

            # Create Deal
            final_deal_title = deal_title or f"{lead_dict['company'] or lead_dict['name']} - Initial Project"
            deal_val = float(lead_dict["value"] or 10000.0)
            cursor.execute("""
                INSERT INTO deals (title, company_id, contact_id, stage, value, close_date, probability, notes)
                VALUES (?, ?, ?, ?, ?, date('now', '+30 days'), 30, ?)
            """, (final_deal_title, company_id, contact_id, deal_stage, deal_val, f"Converted from lead: {lead_dict['name']}"))
            deal_id = cursor.lastrowid

            # Update lead status
            cursor.execute("""
                UPDATE leads
                SET status = 'Converted', converted_contact_id = ?, converted_deal_id = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (contact_id, deal_id, lead_id))

            self.log_activity("lead", lead_id, "stage_change", 'Lead converted to deal and contact', f"Created Contact #{contact_id} and Deal #{deal_id}", conn=conn)
            self.log_activity("deal", deal_id, "note", 'Created from Lead Conversion', f"Converted from lead: {lead_dict['name']}", conn=conn)

            return {
                "lead_id": lead_id,
                "contact_id": contact_id,
                "deal_id": deal_id,
                "company_id": company_id
            }

    # ==========================================
    # TELECALLING METRICS & FOLLOW-UPS
    # ==========================================
    def get_telecalling_stats(self, agent_id: int = None) -> Dict[str, Any]:
        """Aggregate stats for telecalling dashboard in a single SQL query."""
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            where = ""
            params = []
            if agent_id is not None:
                where = " WHERE assigned_agent_id = ?"
                params.append(agent_id)

            cursor.execute(f"""
                SELECT
                    COUNT(*) as total_leads,
                    COALESCE(SUM(CASE WHEN status = 'New' THEN 1 ELSE 0 END), 0) as new_leads,
                    COALESCE(SUM(CASE WHEN status = 'Connected' THEN 1 ELSE 0 END), 0) as connected_leads,
                    COALESCE(SUM(CASE WHEN status = 'Interested' THEN 1 ELSE 0 END), 0) as interested_leads,
                    COALESCE(SUM(CASE WHEN status = 'Not Interested' THEN 1 ELSE 0 END), 0) as not_interested_leads,
                    COALESCE(SUM(call_count), 0) as total_calls,
                    COALESCE(SUM(CASE WHEN followup_datetime != '' AND followup_datetime IS NOT NULL THEN 1 ELSE 0 END), 0) as scheduled_followups
                FROM leads {where}
            """, params)
            row = cursor.fetchone()
            return {
                "total_leads": row["total_leads"] or 0,
                "new_leads": row["new_leads"] or 0,
                "connected_leads": row["connected_leads"] or 0,
                "interested_leads": row["interested_leads"] or 0,
                "not_interested_leads": row["not_interested_leads"] or 0,
                "total_calls": row["total_calls"] or 0,
                "scheduled_followups": row["scheduled_followups"] or 0,
            }

    def get_telecalling_bootstrap(self, agent_id: int = None, include_agents: bool = True) -> Dict[str, Any]:
        """Fetch leads, derived follow-ups, derived stats, and agents in a single DB roundtrip."""
        leads_sql = """
            SELECT l.*,
                   u.full_name as assigned_agent_name,
                   u.username as assigned_agent_username
            FROM leads l
            LEFT JOIN users u ON l.assigned_agent_id = u.id
        """
        leads_params: List[Any] = []
        if agent_id is not None:
            leads_sql += " WHERE l.assigned_agent_id = ?"
            leads_params.append(agent_id)
        leads_sql += " ORDER BY l.created_at DESC"

        agents_sql = """
            SELECT u.id, u.username, u.full_name, u.role, u.created_at,
                   (SELECT COUNT(*) FROM leads WHERE assigned_agent_id = u.id) as assigned_leads_count,
                   (SELECT COUNT(*) FROM leads WHERE assigned_agent_id = u.id AND status = 'Interested') as interested_count,
                   (SELECT COALESCE(SUM(call_count), 0) FROM leads WHERE assigned_agent_id = u.id) as total_calls_made
            FROM users u
            WHERE u.role = 'agent'
            ORDER BY u.full_name ASC
        """

        with get_db(self.db_path) as conn:
            if hasattr(conn, "execute_batch"):
                queries = [(leads_sql, leads_params)]
                if include_agents:
                    queries.append((agents_sql, None))
                batch = conn.execute_batch(queries)
                leads = [dict(r) for r in batch[0]]
                agents = [dict(r) for r in batch[1]] if include_agents and len(batch) > 1 else []
            else:
                cursor = conn.cursor()
                cursor.execute(leads_sql, leads_params)
                leads = [dict(r) for r in cursor.fetchall()]
                if include_agents:
                    cursor.execute(agents_sql)
                    agents = [dict(r) for r in cursor.fetchall()]
                else:
                    agents = []

        followups = sorted(
            [l for l in leads if l.get("followup_datetime")],
            key=lambda x: x["followup_datetime"]
        )
        stats = {
            "total_leads": len(leads),
            "new_leads": sum(1 for l in leads if l.get("status") == "New"),
            "connected_leads": sum(1 for l in leads if l.get("status") == "Connected"),
            "interested_leads": sum(1 for l in leads if l.get("status") == "Interested"),
            "not_interested_leads": sum(1 for l in leads if l.get("status") == "Not Interested"),
            "total_calls": sum(int(l.get("call_count") or 0) for l in leads),
            "scheduled_followups": len(followups),
        }

        return {
            "leads": leads,
            "stats": stats,
            "followups": followups,
            "agents": agents,
        }

    # ==========================================
    # COMPANIES
    # ==========================================
    def list_companies(self, search: str = None) -> List[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            query = """
                SELECT c.*, 
                       (SELECT COUNT(*) FROM contacts WHERE company_id = c.id) as contact_count,
                       (SELECT COUNT(*) FROM deals WHERE company_id = c.id) as deal_count,
                       COALESCE((SELECT SUM(value) FROM deals WHERE company_id = c.id), 0.0) as total_deal_value
                FROM companies c
            """
            params = []
            if search:
                query += " WHERE c.name LIKE ? OR c.industry LIKE ? OR c.email LIKE ?"
                term = f"%{search}%"
                params.extend([term, term, term])
            query += " ORDER BY c.name ASC"
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_company(self, company_id: int) -> Optional[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM companies WHERE id = ?", (company_id,))
            row = cursor.fetchone()
            if not row:
                return None
            data = dict(row)
            cursor.execute("SELECT * FROM contacts WHERE company_id = ? ORDER BY first_name ASC", (company_id,))
            data["contacts"] = [dict(c) for c in cursor.fetchall()]
            cursor.execute("SELECT * FROM deals WHERE company_id = ? ORDER BY created_at DESC", (company_id,))
            data["deals"] = [dict(d) for d in cursor.fetchall()]
            return data

    def create_company(self, data: Dict[str, Any]) -> int:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO companies (name, industry, website, phone, email, address, annual_revenue, employee_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data.get("name", "").strip(),
                data.get("industry", "").strip(),
                data.get("website", "").strip(),
                data.get("phone", "").strip(),
                data.get("email", "").strip(),
                data.get("address", "").strip(),
                float(data.get("annual_revenue") or 0.0),
                int(data.get("employee_count") or 0)
            ))
            comp_id = cursor.lastrowid
            self.log_activity("company", comp_id, "note", f"Company created: {data.get('name')}", conn=conn)
            return comp_id

    def update_company(self, company_id: int, data: Dict[str, Any]) -> bool:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE companies
                SET name = ?, industry = ?, website = ?, phone = ?, email = ?, 
                    address = ?, annual_revenue = ?, employee_count = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                data.get("name", "").strip(),
                data.get("industry", "").strip(),
                data.get("website", "").strip(),
                data.get("phone", "").strip(),
                data.get("email", "").strip(),
                data.get("address", "").strip(),
                float(data.get("annual_revenue") or 0.0),
                int(data.get("employee_count") or 0),
                company_id
            ))
            return cursor.rowcount > 0

    def delete_company(self, company_id: int) -> bool:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM companies WHERE id = ?", (company_id,))
            return cursor.rowcount > 0

    # ==========================================
    # CONTACTS
    # ==========================================
    def list_contacts(self, search: str = None, company_id: int = None, status: str = None) -> List[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            query = """
                SELECT c.*, cmp.name as company_name
                FROM contacts c
                LEFT JOIN companies cmp ON c.company_id = cmp.id
                WHERE 1=1
            """
            params = []
            if search:
                query += " AND (c.first_name LIKE ? OR c.last_name LIKE ? OR c.email LIKE ? OR cmp.name LIKE ?)"
                term = f"%{search}%"
                params.extend([term, term, term, term])
            if company_id:
                query += " AND c.company_id = ?"
                params.append(company_id)
            if status:
                query += " AND c.status = ?"
                params.append(status)
            query += " ORDER BY c.first_name ASC, c.last_name ASC"
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_contact(self, contact_id: int) -> Optional[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT c.*, cmp.name as company_name
                FROM contacts c
                LEFT JOIN companies cmp ON c.company_id = cmp.id
                WHERE c.id = ?
            """, (contact_id,))
            row = cursor.fetchone()
            if not row:
                return None
            data = dict(row)
            cursor.execute("SELECT * FROM deals WHERE contact_id = ? ORDER BY created_at DESC", (contact_id,))
            data["deals"] = [dict(d) for d in cursor.fetchall()]
            cursor.execute("SELECT * FROM activities WHERE entity_type = 'contact' AND entity_id = ? ORDER BY created_at DESC", (contact_id,))
            data["activities"] = [dict(a) for a in cursor.fetchall()]
            return data

    def create_contact(self, data: Dict[str, Any]) -> int:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO contacts (first_name, last_name, company_id, email, phone, title, status, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data.get("first_name", "").strip(),
                data.get("last_name", "").strip(),
                data.get("company_id") if data.get("company_id") else None,
                data.get("email", "").strip(),
                data.get("phone", "").strip(),
                data.get("title", "").strip(),
                data.get("status", "Active"),
                data.get("notes", "").strip()
            ))
            cid = cursor.lastrowid
            self.log_activity("contact", cid, "note", f"Contact added: {data.get('first_name')} {data.get('last_name')}", conn=conn)
            return cid

    def update_contact(self, contact_id: int, data: Dict[str, Any]) -> bool:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE contacts
                SET first_name = ?, last_name = ?, company_id = ?, email = ?, phone = ?, 
                    title = ?, status = ?, notes = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                data.get("first_name", "").strip(),
                data.get("last_name", "").strip(),
                data.get("company_id") if data.get("company_id") else None,
                data.get("email", "").strip(),
                data.get("phone", "").strip(),
                data.get("title", "").strip(),
                data.get("status", "Active"),
                data.get("notes", "").strip(),
                contact_id
            ))
            return cursor.rowcount > 0

    def delete_contact(self, contact_id: int) -> bool:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
            return cursor.rowcount > 0

    # ==========================================
    # DEALS & PIPELINE
    # ==========================================
    def list_deals(self, stage: str = None, company_id: int = None, contact_id: int = None, search: str = None) -> List[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            query = """
                SELECT d.*, 
                       cmp.name as company_name,
                       (cnt.first_name || ' ' || cnt.last_name) as contact_name,
                       cnt.email as contact_email
                FROM deals d
                LEFT JOIN companies cmp ON d.company_id = cmp.id
                LEFT JOIN contacts cnt ON d.contact_id = cnt.id
                WHERE 1=1
            """
            params = []
            if stage:
                query += " AND d.stage = ?"
                params.append(stage)
            if company_id:
                query += " AND d.company_id = ?"
                params.append(company_id)
            if contact_id:
                query += " AND d.contact_id = ?"
                params.append(contact_id)
            if search:
                query += " AND (d.title LIKE ? OR cmp.name LIKE ? OR cnt.first_name LIKE ? OR cnt.last_name LIKE ?)"
                term = f"%{search}%"
                params.extend([term, term, term, term])
            query += " ORDER BY d.created_at DESC"
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_deal(self, deal_id: int) -> Optional[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT d.*, 
                       cmp.name as company_name,
                       (cnt.first_name || ' ' || cnt.last_name) as contact_name,
                       cnt.email as contact_email,
                       cnt.phone as contact_phone
                FROM deals d
                LEFT JOIN companies cmp ON d.company_id = cmp.id
                LEFT JOIN contacts cnt ON d.contact_id = cnt.id
                WHERE d.id = ?
            """, (deal_id,))
            row = cursor.fetchone()
            if not row:
                return None
            data = dict(row)
            cursor.execute("SELECT * FROM activities WHERE entity_type = 'deal' AND entity_id = ? ORDER BY created_at DESC", (deal_id,))
            data["activities"] = [dict(a) for a in cursor.fetchall()]
            cursor.execute("SELECT * FROM tasks WHERE entity_type = 'deal' AND entity_id = ? ORDER BY due_date ASC", (deal_id,))
            data["tasks"] = [dict(t) for t in cursor.fetchall()]
            return data

    def create_deal(self, data: Dict[str, Any]) -> int:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            stage = data.get("stage", "Discovery")
            prob = int(data.get("probability", 50))
            if stage == "Closed Won":
                prob = 100
            elif stage == "Closed Lost":
                prob = 0

            cursor.execute("""
                INSERT INTO deals (title, company_id, contact_id, stage, value, close_date, probability, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data.get("title", "").strip(),
                data.get("company_id") if data.get("company_id") else None,
                data.get("contact_id") if data.get("contact_id") else None,
                stage,
                float(data.get("value") or 0.0),
                data.get("close_date", ""),
                prob,
                data.get("notes", "").strip()
            ))
            did = cursor.lastrowid
            self.log_activity("deal", did, "stage_change", f"Deal created in stage: {stage}", conn=conn)
            return did

    def update_deal(self, deal_id: int, data: Dict[str, Any]) -> bool:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT stage FROM deals WHERE id = ?", (deal_id,))
            current = cursor.fetchone()
            if not current:
                return False
            old_stage = current["stage"]
            new_stage = data.get("stage", old_stage)

            cursor.execute("""
                UPDATE deals
                SET title = ?, company_id = ?, contact_id = ?, stage = ?, value = ?, 
                    close_date = ?, probability = ?, notes = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                data.get("title", "").strip(),
                data.get("company_id") if data.get("company_id") else None,
                data.get("contact_id") if data.get("contact_id") else None,
                new_stage,
                float(data.get("value") or 0.0),
                data.get("close_date", ""),
                int(data.get("probability", 50)),
                data.get("notes", "").strip(),
                deal_id
            ))

            if old_stage != new_stage:
                self.log_activity("deal", deal_id, "stage_change", f"Deal stage changed from '{old_stage}' to '{new_stage}'", conn=conn)

            return cursor.rowcount > 0

    def update_deal_stage(self, deal_id: int, new_stage: str) -> bool:
        if new_stage not in ALL_STAGES:
            raise ValueError(f"Invalid stage: {new_stage}")
        
        prob = 50
        if new_stage == "Discovery": prob = 25
        elif new_stage == "Demo / Meeting": prob = 45
        elif new_stage == "Proposal Sent": prob = 65
        elif new_stage == "Negotiation": prob = 85
        elif new_stage == "Closed Won": prob = 100
        elif new_stage == "Closed Lost": prob = 0

        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT stage FROM deals WHERE id = ?", (deal_id,))
            row = cursor.fetchone()
            if not row:
                return False
            old_stage = row["stage"]
            cursor.execute("""
                UPDATE deals
                SET stage = ?, probability = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (new_stage, prob, deal_id))
            
            self.log_activity("deal", deal_id, "stage_change", f"Stage transitioned from '{old_stage}' to '{new_stage}'", conn=conn)
            return True

    def delete_deal(self, deal_id: int) -> bool:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM deals WHERE id = ?", (deal_id,))
            return cursor.rowcount > 0

    def get_pipeline_summary(self) -> Dict[str, Any]:
        all_deals = self.list_deals()
        stages = {s: {"stage": s, "count": 0, "total_value": 0.0, "deals": []} for s in ALL_STAGES}

        for deal in all_deals:
            stage_name = deal["stage"]
            if stage_name in stages:
                stages[stage_name]["count"] += 1
                stages[stage_name]["total_value"] += deal["value"]
                stages[stage_name]["deals"].append(deal)

        return {
            "stages": list(stages.values()),
            "total_deals": len(all_deals),
            "total_value": sum(d["value"] for d in all_deals)
        }

    # ==========================================
    # TASKS
    # ==========================================
    def list_tasks(self, status: str = None, priority: str = None) -> List[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM tasks WHERE 1=1"
            params = []
            if status:
                query += " AND status = ?"
                params.append(status)
            if priority:
                query += " AND priority = ?"
                params.append(priority)
            query += " ORDER BY CASE WHEN status = 'Completed' THEN 1 ELSE 0 END, due_date ASC"
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_task(self, task_id: int) -> Optional[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def create_task(self, data: Dict[str, Any]) -> int:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO tasks (title, due_date, priority, status, entity_type, entity_id, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                data.get("title", "").strip(),
                data.get("due_date", ""),
                data.get("priority", "Medium"),
                data.get("status", "Pending"),
                data.get("entity_type", ""),
                data.get("entity_id") if data.get("entity_id") else None,
                data.get("notes", "").strip()
            ))
            return cursor.lastrowid

    def update_task(self, task_id: int, data: Dict[str, Any]) -> bool:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE tasks
                SET title = ?, due_date = ?, priority = ?, status = ?, 
                    entity_type = ?, entity_id = ?, notes = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                data.get("title", "").strip(),
                data.get("due_date", ""),
                data.get("priority", "Medium"),
                data.get("status", "Pending"),
                data.get("entity_type", ""),
                data.get("entity_id") if data.get("entity_id") else None,
                data.get("notes", "").strip(),
                task_id
            ))
            return cursor.rowcount > 0

    def toggle_task(self, task_id: int) -> Dict[str, Any]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM tasks WHERE id = ?", (task_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("Task not found")
            new_status = "Pending" if row["status"] == "Completed" else "Completed"
            cursor.execute("UPDATE tasks SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (new_status, task_id))
            return {"task_id": task_id, "status": new_status}

    def delete_task(self, task_id: int) -> bool:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cursor.rowcount > 0

    # ==========================================
    # ACTIVITIES
    # ==========================================
    def log_activity(self, entity_type: str, entity_id: int, activity_type: str, summary: str, details: str = "", conn: sqlite3.Connection = None) -> int:
        if conn is not None:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO activities (entity_type, entity_id, activity_type, summary, details)
                VALUES (?, ?, ?, ?, ?)
            """, (entity_type, entity_id, activity_type, summary, details))
            return cursor.lastrowid

        with get_db(self.db_path) as c:
            cursor = c.cursor()
            cursor.execute("""
                INSERT INTO activities (entity_type, entity_id, activity_type, summary, details)
                VALUES (?, ?, ?, ?, ?)
            """, (entity_type, entity_id, activity_type, summary, details))
            return cursor.lastrowid

    def list_activities(self, entity_type: str = None, entity_id: int = None, limit: int = 50) -> List[Dict[str, Any]]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM activities WHERE 1=1"
            params = []
            if entity_type:
                query += " AND entity_type = ?"
                params.append(entity_type)
            if entity_id:
                query += " AND entity_id = ?"
                params.append(entity_id)
            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    # ==========================================
    # DASHBOARD ANALYTICS
    # ==========================================
    def get_dashboard_stats(self) -> Dict[str, Any]:
        with get_db(self.db_path) as conn:
            cursor = conn.cursor()

            cursor.execute("SELECT COALESCE(SUM(value), 0.0), COUNT(*) FROM deals WHERE stage NOT IN ('Closed Won', 'Closed Lost')")
            pipe_val, active_deals_count = cursor.fetchone()

            cursor.execute("SELECT COALESCE(SUM(value), 0.0), COUNT(*) FROM deals WHERE stage = 'Closed Won'")
            won_val, won_count = cursor.fetchone()

            cursor.execute("SELECT COUNT(*) FROM deals WHERE stage = 'Closed Lost'")
            lost_count = cursor.fetchone()[0]

            total_closed = won_count + lost_count
            win_rate = round((won_count / total_closed * 100), 1) if total_closed > 0 else 0.0

            cursor.execute("SELECT COUNT(*) FROM leads WHERE status != 'Not Interested'")
            open_leads_count = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM contacts")
            total_contacts = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM tasks WHERE status != 'Completed'")
            pending_tasks = cursor.fetchone()[0]

            cursor.execute("SELECT stage, COUNT(*) as count, COALESCE(SUM(value), 0.0) as total_val FROM deals GROUP BY stage")
            stage_rows = {r["stage"]: {"count": r["count"], "value": r["total_val"]} for r in cursor.fetchall()}
            stages_breakdown = [
                {
                    "stage": s,
                    "count": stage_rows.get(s, {}).get("count", 0),
                    "value": stage_rows.get(s, {}).get("value", 0.0)
                }
                for s in ALL_STAGES
            ]

            cursor.execute("SELECT status, COUNT(*) as count FROM leads GROUP BY status ORDER BY count DESC")
            lead_sources = [dict(r) for r in cursor.fetchall()]

            cursor.execute("SELECT * FROM activities ORDER BY created_at DESC LIMIT 8")
            recent_activities = [dict(r) for r in cursor.fetchall()]

            cursor.execute("SELECT * FROM tasks WHERE status != 'Completed' ORDER BY due_date ASC LIMIT 5")
            urgent_tasks = [dict(r) for r in cursor.fetchall()]

            return {
                "active_pipeline_value": pipe_val,
                "won_revenue": won_val,
                "active_deals_count": active_deals_count,
                "won_deals_count": won_count,
                "lost_deals_count": lost_count,
                "win_rate_percent": win_rate,
                "open_leads_count": open_leads_count,
                "total_contacts_count": total_contacts,
                "pending_tasks_count": pending_tasks,
                "stages_breakdown": stages_breakdown,
                "lead_sources": lead_sources,
                "recent_activities": recent_activities,
                "urgent_tasks": urgent_tasks
            }

    # ==========================================
    # CSV EXPORTS & EXCEL IMPORT
    # ==========================================
    def export_csv(self, entity: str = "leads") -> str:
        output = io.StringIO()
        output.write("\ufeff")  # UTF-8 BOM for Microsoft Excel compatibility
        writer = csv.writer(output)

        if entity == "leads":
            records = self.list_leads()
            writer.writerow([
                "Lead ID", "Customer Name", "Mobile Number", "Email Address", "Property / Inquiry",
                "Assigned Telecaller", "Call Status", "Follow-up Date & Time", "Priority",
                "Lead Source", "Calls Made", "Last Called At", "Call Notes & Remarks", "Created At"
            ])
            for r in records:
                writer.writerow([
                    r["id"],
                    r["name"],
                    r["phone"],
                    r["email"],
                    r["company"],
                    r.get("assigned_agent_name", "Unassigned"),
                    r["status"],
                    r["followup_datetime"] or "",
                    r.get("priority") or "Medium",
                    r.get("source") or "Direct",
                    r["call_count"],
                    r["last_called_at"] or "",
                    r["notes"] or "",
                    r["created_at"]
                ])
        elif entity == "contacts":
            records = self.list_contacts()
            writer.writerow(["ID", "First Name", "Last Name", "Company", "Email", "Phone", "Title", "Status", "Notes", "Created At"])
            for r in records:
                writer.writerow([r["id"], r["first_name"], r["last_name"], r.get("company_name", ""), r["email"], r["phone"], r["title"], r["status"], r["notes"], r["created_at"]])
        elif entity == "deals":
            records = self.list_deals()
            writer.writerow(["ID", "Title", "Company", "Contact", "Stage", "Value", "Close Date", "Probability %", "Notes", "Created At"])
            for r in records:
                writer.writerow([r["id"], r["title"], r.get("company_name", ""), r.get("contact_name", ""), r["stage"], r["value"], r["close_date"], r["probability"], r["notes"], r["created_at"]])
        elif entity == "companies":
            records = self.list_companies()
            writer.writerow(["ID", "Name", "Industry", "Website", "Phone", "Email", "Address", "Annual Revenue", "Employees", "Created At"])
            for r in records:
                writer.writerow([r["id"], r["name"], r["industry"], r["website"], r["phone"], r["email"], r["address"], r["annual_revenue"], r["employee_count"], r["created_at"]])
        else:
            raise ValueError(f"Unknown entity for CSV export: {entity}")

        return output.getvalue()

    def save_local_backup(self) -> str:
        """Auto-save current leads to a local CSV backup file on disk when using local SQLite."""
        # Skip redundant remote SELECT roundtrips when persisted in Turso Cloud
        if is_turso_configured() and not is_test_db(self.db_path):
            return ""
        try:
            db_path = self.db_path or get_db_path()
            backup_dir = os.path.dirname(db_path)
            os.makedirs(backup_dir, exist_ok=True)
            backup_path = os.path.join(backup_dir, "leads_backup.csv")
            content = self.export_csv("leads")
            with open(backup_path, "w", encoding="utf-8-sig") as f:
                f.write(content)
            return backup_path
        except Exception:
            return ""

    def get_sample_csv_template(self) -> str:
        """Generate a ready-to-use CSV template for bulk importing leads into SquareFeet CRM."""
        output = io.StringIO()
        output.write("\ufeff")  # UTF-8 BOM for Microsoft Excel compatibility
        writer = csv.writer(output)
        writer.writerow([
            "Customer Name", "Mobile Number", "Email Address", "Property Inquiry",
            "Assigned Telecaller", "Call Status", "Priority", "Lead Source",
            "Follow-up Date Time", "Notes"
        ])
        writer.writerow([
            "Ramesh Kumar", "+91 98765 43210", "ramesh@example.com", "3BHK High-Rise Apartment",
            "", "New", "High", "Website",
            "2026-12-05 14:00", "Inquired about 1650 sq.ft 3BHK flat on Outer Ring Road."
        ])
        writer.writerow([
            "Ananya Roy", "+91 98111 22334", "ananya@example.com", "2400 sq.ft Villa Plot",
            "", "Connected", "High", "Referral",
            "2026-12-06 11:30", "Customer interested in east-facing corner plot."
        ])
        writer.writerow([
            "Vikram Malhotra", "+91 99222 33445", "vikram@example.com", "Commercial IT Office",
            "", "New", "Medium", "Property Expo",
            "", "Looking for 4500 sq.ft commercial space with parking."
        ])
        return output.getvalue()

    def import_leads_csv(self, csv_content: str, default_agent_id: int = None) -> Dict[str, Any]:
        """Import leads from CSV/Excel text with batch duplicate matching and agent auto-assignment."""
        if not csv_content or not csv_content.strip():
            return {"success": False, "imported": 0, "skipped": 0, "errors": ["Uploaded file is empty."]}

        # Strip UTF-8 BOM if present
        if csv_content.startswith("\ufeff"):
            csv_content = csv_content[1:]

        reader = csv.reader(io.StringIO(csv_content))
        try:
            rows = list(reader)
        except Exception as e:
            return {"success": False, "imported": 0, "skipped": 0, "errors": [f"CSV parse error: {str(e)}"]}

        if not rows:
            return {"success": False, "imported": 0, "skipped": 0, "errors": ["No rows found in CSV."]}

        headers = [h.strip().lower() for h in rows[0]]

        def find_col(*aliases):
            for i, h in enumerate(headers):
                for alias in aliases:
                    if alias in h:
                        return i
            return -1

        idx_name = find_col("customer name", "name", "client", "buyer")
        idx_phone = find_col("mobile", "phone", "contact", "cell")
        idx_email = find_col("email", "mail")
        idx_property = find_col("property", "project", "inquiry", "company", "requirement", "unit")
        idx_agent = find_col("agent", "telecaller", "assigned", "executive")
        idx_status = find_col("status", "stage")
        idx_priority = find_col("priority")
        idx_source = find_col("source", "channel")
        idx_followup = find_col("followup", "follow-up", "callback", "schedule")
        idx_notes = find_col("note", "comment", "remark", "discussion")

        imported_count = 0
        skipped_count = 0
        duplicate_count = 0
        errors = []
        seen_phones = set()
        seen_emails = set()

        with get_db(self.db_path) as conn:
            # Pre-load existing leads & agents once instead of querying per row
            existing_leads_sql = "SELECT id, name, phone, email FROM leads"
            agents_sql = """
                SELECT u.id, u.username, u.full_name, COUNT(l.id) as lead_count
                FROM users u
                LEFT JOIN leads l ON l.assigned_agent_id = u.id
                WHERE u.role = 'agent'
                GROUP BY u.id
                ORDER BY lead_count ASC, u.id ASC
            """
            if hasattr(conn, "execute_batch"):
                existing_rows, agent_rows = conn.execute_batch([
                    (existing_leads_sql, None),
                    (agents_sql, None),
                ])
            else:
                cur = conn.cursor()
                cur.execute(existing_leads_sql)
                existing_rows = cur.fetchall()
                cur.execute(agents_sql)
                agent_rows = cur.fetchall()

            existing_phones: Dict[str, Dict[str, Any]] = {}
            existing_emails: Dict[str, Dict[str, Any]] = {}
            for r in existing_rows:
                rd = dict(r)
                np = normalize_phone_digits(rd.get("phone", ""))
                if np and np not in existing_phones:
                    existing_phones[np] = rd
                ne = (rd.get("email") or "").strip().lower()
                if ne and ne not in existing_emails:
                    existing_emails[ne] = rd

            agent_map: Dict[str, int] = {}
            agent_load: List[List[int]] = []  # [count, agent_id]
            for a in agent_rows:
                ad = dict(a)
                if ad.get("username"):
                    agent_map[ad["username"].lower()] = ad["id"]
                if ad.get("full_name"):
                    agent_map[ad["full_name"].lower()] = ad["id"]
                agent_load.append([ad.get("lead_count") or 0, ad["id"]])

            def pick_next_agent() -> Optional[int]:
                if not agent_load:
                    return None
                agent_load.sort(key=lambda item: (item[0], item[1]))
                agent_load[0][0] += 1
                return agent_load[0][1]

            insert_params = []
            for row_num, row in enumerate(rows[1:], start=2):
                if not any(cell.strip() for cell in row):
                    continue  # Skip blank row

                def get_val(idx):
                    return row[idx].strip() if 0 <= idx < len(row) else ""

                name = get_val(idx_name)
                phone = get_val(idx_phone)
                email = get_val(idx_email)
                property_inquiry = get_val(idx_property)
                agent_raw = get_val(idx_agent)
                status_raw = get_val(idx_status) or "New"
                priority_raw = get_val(idx_priority) or "Medium"
                source = get_val(idx_source) or "Excel Import"
                followup = get_val(idx_followup)
                notes = get_val(idx_notes)

                if not name and not phone:
                    skipped_count += 1
                    errors.append(f"Row {row_num}: Skipped (both name and phone are empty)")
                    continue

                if not name:
                    name = f"Inquiry {phone}"

                norm_phone = normalize_phone_digits(phone)
                norm_email = email.strip().lower() if email else ""

                dup = (existing_phones.get(norm_phone) if norm_phone else None) or (
                    existing_emails.get(norm_email) if norm_email else None
                )
                if dup:
                    skipped_count += 1
                    duplicate_count += 1
                    dup_phone = dup.get("phone") or "N/A"
                    errors.append(f"Row {row_num}: Skipped duplicate '{name}' ({phone}) - already exists as Lead #{dup['id']} ('{dup['name']}', Phone: {dup_phone})")
                    continue

                if (norm_phone and norm_phone in seen_phones) or (norm_email and norm_email in seen_emails):
                    skipped_count += 1
                    duplicate_count += 1
                    errors.append(f"Row {row_num}: Skipped duplicate '{name}' ({phone}) - repeated within uploaded file")
                    continue

                if norm_phone:
                    seen_phones.add(norm_phone)
                if norm_email:
                    seen_emails.add(norm_email)

                s_lower = status_raw.lower()
                if "interest" in s_lower and "not" not in s_lower:
                    status = "Interested"
                elif "not" in s_lower or "drop" in s_lower or "reject" in s_lower:
                    status = "Not Interested"
                elif "connect" in s_lower or "call" in s_lower or "talk" in s_lower:
                    status = "Connected"
                else:
                    status = "New"

                p_cap = priority_raw.capitalize()
                if p_cap not in ("High", "Medium", "Low"):
                    p_cap = "Medium"

                assigned_agent_id = None
                if agent_raw:
                    assigned_agent_id = agent_map.get(agent_raw.lower())
                if not assigned_agent_id:
                    assigned_agent_id = default_agent_id
                if not assigned_agent_id:
                    assigned_agent_id = pick_next_agent()

                insert_params.append((
                    name, phone, email, property_inquiry, assigned_agent_id,
                    status, followup, notes, 0, None,
                    source, p_cap, 0.0, 50
                ))

            if insert_params:
                insert_sql = """
                    INSERT INTO leads (
                        name, phone, email, company, assigned_agent_id,
                        status, followup_datetime, notes, call_count, last_called_at,
                        source, priority, value, score
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                cursor = conn.cursor()
                cursor.executemany(insert_sql, insert_params)
                imported_count = len(insert_params)
                self.log_activity(
                    "lead", 0, "note",
                    f"Bulk CSV import: {imported_count} lead(s) added",
                    conn=conn
                )

        if imported_count > 0:
            self.save_local_backup()

        return {
            "success": True,
            "imported": imported_count,
            "skipped": skipped_count,
            "duplicates": duplicate_count,
            "errors": errors[:15]
        }
