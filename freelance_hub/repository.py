"""Data access and domain workflow repository for GigBridge."""
import secrets
import sqlite3
from typing import Any, Dict, List, Optional

from .database import get_connection, hash_password, utc_now_iso, verify_password

AVATAR_COLORS = {
    "client": "#4f46e5",
    "freelancer": "#059669",
    "admin": "#0f172a",
}


class FreelanceRepository:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        return get_connection(self.db_path)

    @staticmethod
    def _sanitize_user(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        if not row:
            return None
        d = dict(row)
        d.pop("password_hash", None)
        return d

    # ------------------------------------------------------------------
    # Authentication & Users
    # ------------------------------------------------------------------
    def register_user(
        self,
        name: str,
        email: str,
        password: str,
        role: str,
        title: str = "",
        skills: str = "",
        bio: str = "",
    ) -> Dict[str, Any]:
        clean_name = name.strip()
        clean_email = email.strip().lower()
        clean_role = role.strip().lower()
        if not clean_name or not clean_email or not password:
            raise ValueError("Name, email, and password are required.")
        if clean_role not in ("client", "freelancer"):
            raise ValueError("Public registration only supports client or freelancer roles.")
        if len(password) < 4:
            raise ValueError("Password must be at least 4 characters.")

        conn = self._conn()
        try:
            existing = conn.execute(
                "SELECT id FROM users WHERE email = ?", (clean_email,)
            ).fetchone()
            if existing:
                raise ValueError("An account with this email already exists.")

            now = utc_now_iso()
            color = AVATAR_COLORS.get(clean_role, "#4f46e5")
            cur = conn.execute(
                """
                INSERT INTO users (name, email, password_hash, role, title, skills, bio, avatar_color, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_name,
                    clean_email,
                    hash_password(password),
                    clean_role,
                    title.strip() or ("Hiring Manager" if clean_role == "client" else "Freelancer" if clean_role == "freelancer" else "Administrator"),
                    skills.strip(),
                    bio.strip(),
                    color,
                    now,
                ),
            )
            user_id = cur.lastrowid
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, user_id, now),
            )
            conn.commit()
            user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return {"token": token, "user": self._sanitize_user(user_row)}
        finally:
            conn.close()

    def login_user(self, email: str, password: str) -> Dict[str, Any]:
        clean_email = email.strip().lower()
        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (clean_email,)).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                raise ValueError("Invalid email or password.")
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, row["id"], utc_now_iso()),
            )
            conn.commit()
            return {"token": token, "user": self._sanitize_user(row)}
        finally:
            conn.close()

    def login_demo_role(self, role: str) -> Dict[str, Any]:
        clean_role = role.strip().lower()
        if clean_role not in ("client", "freelancer", "admin"):
            raise ValueError("Unknown demo role.")
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE role = ? ORDER BY id ASC LIMIT 1",
                (clean_role,),
            ).fetchone()
            if not row:
                raise ValueError(f"No demo user configured for role '{clean_role}'.")
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, row["id"], utc_now_iso()),
            )
            conn.commit()
            return {"token": token, "user": self._sanitize_user(row)}
        finally:
            conn.close()

    def get_user_by_token(self, token: str) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        conn = self._conn()
        try:
            row = conn.execute(
                """
                SELECT u.* FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ?
                """,
                (token,),
            ).fetchone()
            return self._sanitize_user(row)
        finally:
            conn.close()

    def logout_token(self, token: str) -> None:
        if not token:
            return
        conn = self._conn()
        try:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
        finally:
            conn.close()

    def list_users(self, viewer_role: str = "client", role: Optional[str] = None) -> List[Dict[str, Any]]:
        is_admin = viewer_role == "admin"
        if not is_admin and role == "admin":
            raise PermissionError("Admin profiles are only visible to Admin.")

        conn = self._conn()
        try:
            if role:
                if is_admin:
                    rows = conn.execute(
                        "SELECT * FROM users WHERE role = ? ORDER BY name ASC", (role,)
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM users WHERE role = ? AND role != 'admin' ORDER BY name ASC",
                        (role,),
                    ).fetchall()
            elif is_admin:
                rows = conn.execute("SELECT * FROM users ORDER BY role ASC, name ASC").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM users WHERE role != 'admin' ORDER BY role ASC, name ASC"
                ).fetchall()
            return [self._sanitize_user(r) for r in rows]
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Gigs & Task Lifecycle
    # ------------------------------------------------------------------
    def _fetch_gig_row(self, conn: sqlite3.Connection, gig_id: int) -> Optional[Dict[str, Any]]:
        row = conn.execute(
            """
            SELECT g.*,
                   p.name AS poster_name, p.email AS poster_email, p.title AS poster_title, p.avatar_color AS poster_color,
                   a.name AS assignee_name, a.email AS assignee_email, a.title AS assignee_title, a.avatar_color AS assignee_color
            FROM gigs g
            JOIN users p ON p.id = g.posted_by_id
            LEFT JOIN users a ON a.id = g.assigned_to_id
            WHERE g.id = ?
            """,
            (gig_id,),
        ).fetchone()
        return dict(row) if row else None

    def list_gigs(
        self,
        status: Optional[str] = None,
        category: Optional[str] = None,
        search: Optional[str] = None,
        posted_by_id: Optional[int] = None,
        assigned_to_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        clauses = ["1=1"]
        params: List[Any] = []
        if status and status != "all":
            clauses.append("g.status = ?")
            params.append(status)
        if category and category != "all":
            clauses.append("g.category = ?")
            params.append(category)
        if posted_by_id is not None:
            clauses.append("g.posted_by_id = ?")
            params.append(posted_by_id)
        if assigned_to_id is not None:
            clauses.append("g.assigned_to_id = ?")
            params.append(assigned_to_id)
        if search:
            like = f"%{search.strip()}%"
            clauses.append(
                "(g.title LIKE ? OR g.description LIKE ? OR g.work_details LIKE ? OR g.skills_required LIKE ?)"
            )
            params.extend([like, like, like, like])

        sql = f"""
            SELECT g.*,
                   p.name AS poster_name, p.email AS poster_email, p.title AS poster_title, p.avatar_color AS poster_color,
                   a.name AS assignee_name, a.email AS assignee_email, a.title AS assignee_title, a.avatar_color AS assignee_color
            FROM gigs g
            JOIN users p ON p.id = g.posted_by_id
            LEFT JOIN users a ON a.id = g.assigned_to_id
            WHERE {' AND '.join(clauses)}
            ORDER BY g.id DESC
        """
        conn = self._conn()
        try:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_gig(self, gig_id: int) -> Optional[Dict[str, Any]]:
        conn = self._conn()
        try:
            return self._fetch_gig_row(conn, gig_id)
        finally:
            conn.close()

    def create_gig(self, user: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        if user["role"] not in ("client", "admin"):
            raise PermissionError("Only Hire Freelancer (client) and Admin accounts can upload gigs.")

        title = str(payload.get("title", "")).strip()
        category = str(payload.get("category", "General")).strip() or "General"
        description = str(payload.get("description", "")).strip()
        work_details = str(payload.get("work_details", "")).strip()
        deliverables = str(payload.get("deliverables", "")).strip()
        skills_required = str(payload.get("skills_required", "")).strip()
        deadline = str(payload.get("deadline", "")).strip()
        attachment_name = str(payload.get("attachment_name", "")).strip()
        attachment_path = str(payload.get("attachment_path", "")).strip()

        try:
            budget = float(payload.get("budget", 0) or 0)
        except (TypeError, ValueError):
            raise ValueError("Budget must be a valid number.")

        if not title or not description or not work_details:
            raise ValueError("Gig title, summary description, and detailed work instructions are required.")
        if budget < 0:
            raise ValueError("Budget cannot be negative.")

        conn = self._conn()
        try:
            cur = conn.execute(
                """
                INSERT INTO gigs (
                    title, category, description, work_details, deliverables, skills_required,
                    budget, deadline, attachment_name, attachment_path,
                    posted_by_id, posted_by_role, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)
                """,
                (
                    title,
                    category,
                    description,
                    work_details,
                    deliverables,
                    skills_required,
                    budget,
                    deadline,
                    attachment_name,
                    attachment_path,
                    user["id"],
                    user["role"],
                    utc_now_iso(),
                ),
            )
            gig_id = cur.lastrowid
            conn.commit()
            return self._fetch_gig_row(conn, gig_id)
        finally:
            conn.close()

    def update_gig(self, user: Dict[str, Any], gig_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        conn = self._conn()
        try:
            gig = conn.execute("SELECT * FROM gigs WHERE id = ?", (gig_id,)).fetchone()
            if not gig:
                raise LookupError("Gig not found.")
            if user["role"] != "admin" and gig["posted_by_id"] != user["id"]:
                raise PermissionError("Only the gig owner or admin can update this gig.")

            fields = {}
            for key in (
                "title",
                "category",
                "description",
                "work_details",
                "deliverables",
                "skills_required",
                "deadline",
                "attachment_name",
                "attachment_path",
            ):
                if key in payload and payload[key] is not None:
                    fields[key] = str(payload[key]).strip()
            if "budget" in payload and payload["budget"] is not None:
                fields["budget"] = float(payload["budget"])

            if not fields:
                return self._fetch_gig_row(conn, gig_id)

            set_clause = ", ".join(f"{k} = ?" for k in fields)
            values = list(fields.values()) + [gig_id]
            conn.execute(f"UPDATE gigs SET {set_clause} WHERE id = ?", values)
            conn.commit()
            return self._fetch_gig_row(conn, gig_id)
        finally:
            conn.close()

    def delete_gig(self, user: Dict[str, Any], gig_id: int) -> None:
        conn = self._conn()
        try:
            gig = conn.execute("SELECT * FROM gigs WHERE id = ?", (gig_id,)).fetchone()
            if not gig:
                raise LookupError("Gig not found.")
            if user["role"] != "admin" and gig["posted_by_id"] != user["id"]:
                raise PermissionError("Only the gig owner or admin can delete this gig.")
            conn.execute("DELETE FROM gigs WHERE id = ?", (gig_id,))
            conn.commit()
        finally:
            conn.close()

    def accept_gig(self, user: Dict[str, Any], gig_id: int) -> Dict[str, Any]:
        if user["role"] != "freelancer":
            raise PermissionError("Only Work Freelancer accounts can accept gigs.")

        conn = self._conn()
        try:
            gig = conn.execute("SELECT * FROM gigs WHERE id = ?", (gig_id,)).fetchone()
            if not gig:
                raise LookupError("Gig not found.")
            if gig["status"] != "open":
                raise ValueError("This gig has already been accepted or closed.")

            now = utc_now_iso()
            conn.execute(
                """
                UPDATE gigs
                SET assigned_to_id = ?, status = 'in_progress', accepted_at = ?, revision_note = ''
                WHERE id = ?
                """,
                (user["id"], now, gig_id),
            )
            conv_id = self._ensure_gig_conversation(
                conn,
                gig_id=gig_id,
                title=f"Gig: {gig['title']}",
                user_a_id=gig["posted_by_id"],
                user_b_id=user["id"],
                now=now,
            )
            conn.execute(
                """
                INSERT INTO messages (conversation_id, sender_id, message_type, content, created_at)
                VALUES (?, ?, 'system', ?, ?)
                """,
                (
                    conv_id,
                    user["id"],
                    f"{user['name']} accepted the gig and started working on this task.",
                    now,
                ),
            )
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
            conn.commit()
            updated = self._fetch_gig_row(conn, gig_id)
            updated["conversation_id"] = conv_id
            return updated
        finally:
            conn.close()

    def complete_gig(
        self,
        user: Dict[str, Any],
        gig_id: int,
        submission_notes: str = "",
        submission_url: str = "",
        submission_file_name: str = "",
        submission_file_path: str = "",
    ) -> Dict[str, Any]:
        if user["role"] not in ("freelancer", "admin"):
            raise PermissionError("Only the assigned freelancer can submit and complete this task.")

        conn = self._conn()
        try:
            gig = conn.execute("SELECT * FROM gigs WHERE id = ?", (gig_id,)).fetchone()
            if not gig:
                raise LookupError("Gig not found.")
            if user["role"] != "admin" and gig["assigned_to_id"] != user["id"]:
                raise PermissionError("You are not assigned to this gig.")
            if gig["status"] != "in_progress":
                raise ValueError("Only in-progress tasks can be marked completed.")

            now = utc_now_iso()
            notes = submission_notes.strip() or "Task completed and ready for review."
            url = submission_url.strip()
            conn.execute(
                """
                UPDATE gigs
                SET status = 'completed',
                    submission_notes = ?,
                    submission_url = ?,
                    submission_file_name = ?,
                    submission_file_path = ?,
                    completed_at = ?
                WHERE id = ?
                """,
                (notes, url, submission_file_name.strip(), submission_file_path.strip(), now, gig_id),
            )

            if gig["assigned_to_id"]:
                conv_id = self._ensure_gig_conversation(
                    conn,
                    gig_id=gig_id,
                    title=f"Gig: {gig['title']}",
                    user_a_id=gig["posted_by_id"],
                    user_b_id=gig["assigned_to_id"],
                    now=now,
                )
                msg = f"{user['name']} marked the task as Completed: {notes}"
                if url:
                    msg += f" (Link: {url})"
                conn.execute(
                    """
                    INSERT INTO messages (conversation_id, sender_id, message_type, content, attachment_name, attachment_path, created_at)
                    VALUES (?, ?, 'system', ?, ?, ?, ?)
                    """,
                    (conv_id, user["id"], msg, submission_file_name.strip(), submission_file_path.strip(), now),
                )
                conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))

            conn.commit()
            return self._fetch_gig_row(conn, gig_id)
        finally:
            conn.close()

    def review_gig(
        self,
        user: Dict[str, Any],
        gig_id: int,
        decision: str,
        note: str = "",
    ) -> Dict[str, Any]:
        conn = self._conn()
        try:
            gig = conn.execute("SELECT * FROM gigs WHERE id = ?", (gig_id,)).fetchone()
            if not gig:
                raise LookupError("Gig not found.")
            if user["role"] != "admin" and gig["posted_by_id"] != user["id"]:
                raise PermissionError("Only the gig poster or admin can review this completion.")
            if gig["status"] != "completed":
                raise ValueError("Only completed gigs can be approved or sent back for revision.")

            now = utc_now_iso()
            clean_decision = decision.strip().lower()
            if clean_decision == "approve":
                conn.execute(
                    "UPDATE gigs SET status = 'approved', approved_at = ?, revision_note = '' WHERE id = ?",
                    (now, gig_id),
                )
                system_msg = f"{user['name']} approved the completed work. Gig finalized!"
            elif clean_decision == "revise":
                reason = note.strip() or "Please review feedback and resubmit."
                conn.execute(
                    "UPDATE gigs SET status = 'in_progress', revision_note = ? WHERE id = ?",
                    (reason, gig_id),
                )
                system_msg = f"{user['name']} requested a revision: {reason}"
            else:
                raise ValueError("Decision must be 'approve' or 'revise'.")

            if gig["assigned_to_id"]:
                conv_id = self._ensure_gig_conversation(
                    conn,
                    gig_id=gig_id,
                    title=f"Gig: {gig['title']}",
                    user_a_id=gig["posted_by_id"],
                    user_b_id=gig["assigned_to_id"],
                    now=now,
                )
                conn.execute(
                    """
                    INSERT INTO messages (conversation_id, sender_id, message_type, content, created_at)
                    VALUES (?, ?, 'system', ?, ?)
                    """,
                    (conv_id, user["id"], system_msg, now),
                )
                conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))

            conn.commit()
            return self._fetch_gig_row(conn, gig_id)
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Chat & Conversations
    # ------------------------------------------------------------------
    def _ensure_gig_conversation(
        self,
        conn: sqlite3.Connection,
        gig_id: Optional[int],
        title: str,
        user_a_id: int,
        user_b_id: int,
        now: str,
    ) -> int:
        if gig_id is not None:
            row = conn.execute(
                """
                SELECT id FROM conversations
                WHERE gig_id = ?
                  AND ((participant_a_id = ? AND participant_b_id = ?)
                    OR (participant_a_id = ? AND participant_b_id = ?))
                LIMIT 1
                """,
                (gig_id, user_a_id, user_b_id, user_b_id, user_a_id),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT id FROM conversations
                WHERE gig_id IS NULL
                  AND ((participant_a_id = ? AND participant_b_id = ?)
                    OR (participant_a_id = ? AND participant_b_id = ?))
                LIMIT 1
                """,
                (user_a_id, user_b_id, user_b_id, user_a_id),
            ).fetchone()

        if row:
            return row["id"]

        cur = conn.execute(
            """
            INSERT INTO conversations (gig_id, title, participant_a_id, participant_b_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (gig_id, title, user_a_id, user_b_id, now, now),
        )
        return cur.lastrowid

    def start_or_get_conversation(
        self,
        user: Dict[str, Any],
        target_user_id: int,
        gig_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        if target_user_id == user["id"]:
            raise ValueError("Cannot open a conversation with yourself.")

        conn = self._conn()
        try:
            target = conn.execute("SELECT id, name, role FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if not target:
                raise LookupError("Recipient user not found.")

            title = f"Direct Chat: {user['name']} & {target['name']}"
            if gig_id is not None:
                gig = conn.execute("SELECT id, title FROM gigs WHERE id = ?", (gig_id,)).fetchone()
                if not gig:
                    raise LookupError("Gig not found.")
                title = f"Gig: {gig['title']}"

            now = utc_now_iso()
            conv_id = self._ensure_gig_conversation(
                conn,
                gig_id=gig_id,
                title=title,
                user_a_id=user["id"],
                user_b_id=target_user_id,
                now=now,
            )
            conn.commit()
            return self.get_conversation(user, conv_id)
        finally:
            conn.close()

    def list_conversations(self, user: Dict[str, Any], scope: str = "mine") -> List[Dict[str, Any]]:
        conn = self._conn()
        try:
            if user["role"] == "admin" and scope == "all":
                where = "1=1"
                params: tuple = ()
            else:
                where = "(c.participant_a_id = ? OR c.participant_b_id = ?)"
                params = (user["id"], user["id"])

            rows = conn.execute(
                f"""
                SELECT c.*,
                       ua.name AS a_name, ua.role AS a_role, ua.avatar_color AS a_color, ua.title AS a_title,
                       ub.name AS b_name, ub.role AS b_role, ub.avatar_color AS b_color, ub.title AS b_title,
                       g.status AS gig_status, g.budget AS gig_budget,
                       (SELECT m.content FROM messages m WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1) AS last_message,
                       (SELECT m.created_at FROM messages m WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1) AS last_message_at,
                       (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
                FROM conversations c
                JOIN users ua ON ua.id = c.participant_a_id
                JOIN users ub ON ub.id = c.participant_b_id
                LEFT JOIN gigs g ON g.id = c.gig_id
                WHERE {where}
                ORDER BY c.updated_at DESC, c.id DESC
                """,
                params,
            ).fetchall()

            results = []
            for r in rows:
                d = dict(r)
                if d["participant_a_id"] == user["id"]:
                    d["peer_id"] = d["participant_b_id"]
                    d["peer_name"] = d["b_name"]
                    d["peer_role"] = d["b_role"]
                    d["peer_color"] = d["b_color"]
                    d["peer_title"] = d["b_title"]
                else:
                    d["peer_id"] = d["participant_a_id"]
                    d["peer_name"] = d["a_name"]
                    d["peer_role"] = d["a_role"]
                    d["peer_color"] = d["a_color"]
                    d["peer_title"] = d["a_title"]
                results.append(d)
            return results
        finally:
            conn.close()

    def get_conversation(self, user: Dict[str, Any], conv_id: int) -> Dict[str, Any]:
        conn = self._conn()
        try:
            row = conn.execute(
                """
                SELECT c.*,
                       ua.name AS a_name, ua.role AS a_role, ua.avatar_color AS a_color,
                       ub.name AS b_name, ub.role AS b_role, ub.avatar_color AS b_color,
                       g.status AS gig_status, g.budget AS gig_budget
                FROM conversations c
                JOIN users ua ON ua.id = c.participant_a_id
                JOIN users ub ON ub.id = c.participant_b_id
                LEFT JOIN gigs g ON g.id = c.gig_id
                WHERE c.id = ?
                """,
                (conv_id,),
            ).fetchone()
            if not row:
                raise LookupError("Conversation not found.")
            if user["role"] != "admin" and user["id"] not in (
                row["participant_a_id"],
                row["participant_b_id"],
            ):
                raise PermissionError("You do not have access to this conversation.")
            d = dict(row)
            if d["participant_a_id"] == user["id"]:
                d["peer_id"] = d["participant_b_id"]
                d["peer_name"] = d["b_name"]
                d["peer_role"] = d["b_role"]
                d["peer_color"] = d["b_color"]
            else:
                d["peer_id"] = d["participant_a_id"]
                d["peer_name"] = d["a_name"]
                d["peer_role"] = d["a_role"]
                d["peer_color"] = d["a_color"]
            return d
        finally:
            conn.close()

    def list_messages(self, user: Dict[str, Any], conv_id: int, after_id: int = 0) -> List[Dict[str, Any]]:
        self.get_conversation(user, conv_id)
        conn = self._conn()
        try:
            rows = conn.execute(
                """
                SELECT m.*, u.name AS sender_name, u.role AS sender_role, u.avatar_color AS sender_color
                FROM messages m
                JOIN users u ON u.id = m.sender_id
                WHERE m.conversation_id = ? AND m.id > ?
                ORDER BY m.id ASC
                """,
                (conv_id, after_id),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def send_message(
        self,
        user: Dict[str, Any],
        conv_id: int,
        content: str,
        attachment_name: str = "",
        attachment_path: str = "",
    ) -> Dict[str, Any]:
        self.get_conversation(user, conv_id)
        clean_content = content.strip()
        if not clean_content and not attachment_path:
            raise ValueError("Message content or file attachment is required.")

        msg_type = "file" if attachment_path and not clean_content else "text"
        text = clean_content or f"Shared file: {attachment_name}"
        now = utc_now_iso()

        conn = self._conn()
        try:
            cur = conn.execute(
                """
                INSERT INTO messages (conversation_id, sender_id, message_type, content, attachment_name, attachment_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (conv_id, user["id"], msg_type, text, attachment_name.strip(), attachment_path.strip(), now),
            )
            msg_id = cur.lastrowid
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
            conn.commit()
            row = conn.execute(
                """
                SELECT m.*, u.name AS sender_name, u.role AS sender_role, u.avatar_color AS sender_color
                FROM messages m
                JOIN users u ON u.id = m.sender_id
                WHERE m.id = ?
                """,
                (msg_id,),
            ).fetchone()
            return dict(row)
        finally:
            conn.close()

    def get_stats(self) -> Dict[str, Any]:
        conn = self._conn()
        try:
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_gigs,
                    SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_gigs,
                    SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress_gigs,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_gigs,
                    SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_gigs,
                    COALESCE(SUM(budget), 0) AS total_budget
                FROM gigs
                """
            ).fetchone()
            users = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN role = 'client' THEN 1 ELSE 0 END) AS clients,
                    SUM(CASE WHEN role = 'freelancer' THEN 1 ELSE 0 END) AS freelancers,
                    SUM(CASE WHEN role = 'admin' THEN 1 ELSE 0 END) AS admins
                FROM users
                """
            ).fetchone()
            return {**(dict(totals) if totals else {}), **(dict(users) if users else {})}
        finally:
            conn.close()
