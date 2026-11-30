"""
Database configuration, schema creation, connection utilities, and fixture seeding for the CRM application.
Supports Admin / Agent users, lead assignment, one-tap calling, and follow-up scheduling.
"""
import os
import sqlite3
import hashlib
from typing import Generator, Any
from contextlib import contextmanager

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

DB_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(DB_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "crm.db")

DEFAULT_TURSO_URL = "libsql://squarefeet-crm-murali138.aws-ap-south-1.turso.io"
DEFAULT_TURSO_TOKEN = "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9.eyJhIjoicnciLCJpYXQiOjE3OTYwNTI2MDEsImlkIjoiMDFhMjJkMTMtMTMwMS03MGYwLTgwZDgtZGY4NWRjYTNkMjhkIiwia2lkIjoiazBNRjNWcE43WE1uQmFseWpUWFRtQXJ0TmZlNWxZcHoyZFhYdmFNdEFwQSIsInJpZCI6ImRhY2Y1YzNkLThkYTEtNDEwZS04MDhkLWQ2ZWY5NTQzNmQyZiJ9.gho1adc__BakfVbNjNTyM5DPbxK2GvC5VPbkUWe2XMZqwkfOt2_ILeF3_XQ9F_MgsfwCdEWpoRoFBqR10LhDCw"

def is_turso_configured() -> bool:
    """Check if Turso Cloud Database URL and Token are provided."""
    if os.environ.get("CRM_FORCE_SQLITE") == "1":
        return False
    url = os.environ.get("TURSO_DATABASE_URL") or os.environ.get("DATABASE_URL") or DEFAULT_TURSO_URL
    token = os.environ.get("TURSO_AUTH_TOKEN") or DEFAULT_TURSO_TOKEN
    return bool(url.strip() and token.strip() and ("turso.io" in url or "libsql://" in url))

def get_turso_credentials():
    url = os.environ.get("TURSO_DATABASE_URL") or os.environ.get("DATABASE_URL") or DEFAULT_TURSO_URL
    token = os.environ.get("TURSO_AUTH_TOKEN") or DEFAULT_TURSO_TOKEN
    return url.strip(), token.strip()

def hash_password(pwd: str) -> str:
    """Generate SHA-256 hash for passwords."""
    return hashlib.sha256(pwd.strip().encode("utf-8")).hexdigest()

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'agent', -- 'admin' or 'agent'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    industry TEXT DEFAULT '',
    website TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    address TEXT DEFAULT '',
    annual_revenue REAL DEFAULT 0.0,
    employee_count INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    company_id INTEGER,
    email TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    title TEXT DEFAULT '',
    status TEXT DEFAULT 'Active',
    notes TEXT DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '',
    email TEXT DEFAULT '',
    company TEXT DEFAULT '',
    assigned_agent_id INTEGER,
    status TEXT DEFAULT 'New', -- New, Connected, Interested, Not Interested, Converted
    followup_datetime TEXT DEFAULT '', -- YYYY-MM-DD HH:MM
    notes TEXT DEFAULT '',
    call_count INTEGER DEFAULT 0,
    last_called_at TIMESTAMP,
    source TEXT DEFAULT 'Manual Entry',
    priority TEXT DEFAULT 'Medium', -- High, Medium, Low
    value REAL DEFAULT 0.0,
    score INTEGER DEFAULT 50,
    converted_contact_id INTEGER,
    converted_deal_id INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (assigned_agent_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (converted_contact_id) REFERENCES contacts(id) ON DELETE SET NULL,
    FOREIGN KEY (converted_deal_id) REFERENCES deals(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    company_id INTEGER,
    contact_id INTEGER,
    stage TEXT NOT NULL DEFAULT 'Discovery', -- Discovery, Demo / Meeting, Proposal Sent, Negotiation, Closed Won, Closed Lost
    value REAL NOT NULL DEFAULT 0.0,
    close_date TEXT DEFAULT '',
    probability INTEGER DEFAULT 50,
    notes TEXT DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE SET NULL,
    FOREIGN KEY (contact_id) REFERENCES contacts(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    due_date TEXT DEFAULT '',
    priority TEXT DEFAULT 'Medium',
    status TEXT DEFAULT 'Pending',
    entity_type TEXT DEFAULT '',
    entity_id INTEGER DEFAULT NULL,
    notes TEXT DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS activities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL, -- lead, contact, company, deal
    entity_id INTEGER NOT NULL,
    activity_type TEXT NOT NULL, -- call, email, meeting, note, stage_change, task
    summary TEXT NOT NULL,
    details TEXT DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_leads_agent ON leads(assigned_agent_id);
CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_followup ON leads(followup_datetime);
CREATE INDEX IF NOT EXISTS idx_contacts_company ON contacts(company_id);
CREATE INDEX IF NOT EXISTS idx_deals_company ON deals(company_id);
CREATE INDEX IF NOT EXISTS idx_deals_stage ON deals(stage);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_activities_entity ON activities(entity_type, entity_id);
"""

def get_db_path() -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.environ.get("CRM_DB_PATH", DEFAULT_DB_PATH)

def is_test_db(path: Any) -> bool:
    if not path:
        return False
    p = str(path).lower()
    return "tmp" in p or "temp" in p or "test" in p

def get_connection(db_path: str = None) -> Any:
    # If running unit test with a temporary sqlite file, use SQLite
    if db_path is not None and is_test_db(db_path):
        conn = sqlite3.connect(db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
        except Exception:
            pass
        return conn

    # Always use Turso Cloud database if configured
    if is_turso_configured():
        from .turso_db import connect_turso
        url, token = get_turso_credentials()
        return connect_turso(url, token)

    if db_path is None:
        db_path = get_db_path()
    conn = sqlite3.connect(db_path, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
    except Exception:
        pass
    return conn

@contextmanager
def get_db(db_path: str = None) -> Generator[Any, None, None]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db(db_path: str = None, seed_if_empty: bool = True) -> None:
    """Initialize database tables and optionally seed if empty."""
    with get_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        cursor = conn.cursor()
        # Clean up legacy demo agents if present in existing databases
        cursor.execute("DELETE FROM users WHERE username IN ('agent1', 'agent2')")
        if seed_if_empty:
            cursor.execute("SELECT COUNT(*) FROM users")
            count = cursor.fetchone()[0]
            if count == 0:
                seed_data(conn)

def seed_data(conn: sqlite3.Connection) -> None:
    """Initialize system users (Admin only) with zero demo data."""
    cursor = conn.cursor()

    # 1. Users (Admin only)
    users = [
        ("admin", hash_password("admin123"), "Super Administrator", "admin"),
    ]
    cursor.executemany("""
        INSERT INTO users (username, password_hash, full_name, role)
        VALUES (?, ?, ?, ?)
    """, users)

def reset_database(db_path: str = None, preserve_admin_sessions: bool = True) -> None:
    """Wipe all existing CRM data tables and re-seed clean telecalling & CRM data.
    When preserve_admin_sessions is True, keeps the super administrator account and active
    admin sessions so the admin is not abruptly disconnected.
    """
    if db_path is None:
        db_path = get_db_path()
    
    with get_db(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = OFF;")
        # Clear all entity and interaction data
        tables = ["activities", "tasks", "deals", "leads", "contacts", "companies"]
        for table in tables:
            cursor.execute(f"DELETE FROM {table};")
        
        if preserve_admin_sessions:
            # Delete non-admin sessions and non-admin users (agents)
            cursor.execute("DELETE FROM sessions WHERE user_id NOT IN (SELECT id FROM users WHERE role = 'admin');")
            cursor.execute("DELETE FROM users WHERE role != 'admin';")
            # If no admin exists for some reason, re-seed admin
            cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
            if cursor.fetchone()[0] == 0:
                seed_data(conn)
        else:
            cursor.execute("DELETE FROM sessions;")
            cursor.execute("DELETE FROM users;")
            seed_data(conn)

        cursor.execute("PRAGMA foreign_keys = ON;")

    # Reset local backup CSV to empty template
    try:
        backup_dir = os.path.dirname(db_path)
        backup_path = os.path.join(backup_dir, "leads_backup.csv")
        if os.path.exists(backup_path):
            with open(backup_path, "w", encoding="utf-8-sig") as f:
                f.write("\ufeffCustomer Name,Mobile Number,Email Address,Property Inquiry,Assigned Telecaller,Call Status,Priority,Lead Source,Follow-up Date Time,Notes\n")
    except Exception:
        pass
