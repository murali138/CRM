"""
Database configuration, schema creation, connection utilities, and fixture seeding for the CRM application.
Supports Admin / Agent users, lead assignment, one-tap calling, and follow-up scheduling.
"""
import os
import sqlite3
import hashlib
from typing import Generator
from contextlib import contextmanager

DB_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(DB_DIR, "data")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "crm.db")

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

def get_connection(db_path: str = None) -> sqlite3.Connection:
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
def get_db(db_path: str = None) -> Generator[sqlite3.Connection, None, None]:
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
        if seed_if_empty:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM users")
            count = cursor.fetchone()[0]
            if count == 0:
                seed_data(conn)

def seed_data(conn: sqlite3.Connection) -> None:
    """Populate database with rich, realistic telecalling and CRM data."""
    cursor = conn.cursor()

    # 1. Users (Admin + Agents)
    users = [
        ("admin", hash_password("admin123"), "Super Administrator", "admin"),
        ("agent1", hash_password("agent123"), "Priya Sharma (Real Estate Consultant)", "agent"),
        ("agent2", hash_password("agent123"), "Rahul Verma (Property Desk)", "agent"),
    ]
    cursor.executemany("""
        INSERT INTO users (username, password_hash, full_name, role)
        VALUES (?, ?, ?, ?)
    """, users)

    # 2. Companies / Real Estate Developments
    companies = [
        ("Prestige Square Properties", "Residential High-Rise", "https://prestigesquare.in", "+91 98765 43210", "sales@prestigesquare.in", "Outer Ring Road, Bangalore", 50000000.0, 120),
        ("Green Valley Villas", "Gated Villa Community", "https://greenvalleyvillas.com", "+91 98111 22334", "info@greenvalleyvillas.com", "Airport Highway, Delhi NCR", 75000000.0, 85),
        ("Emerald Heights Residency", "Luxury Apartments", "https://emeraldheights.in", "+91 99222 33445", "enquiry@emeraldheights.in", "Bandra Kurla Complex, Mumbai", 120000000.0, 200),
        ("Skyline Urban Spaces", "Commercial & Retail", "https://skylineurban.org", "+91 96444 55667", "leasing@skylineurban.org", "Anna Salai, Chennai", 65000000.0, 90),
        ("TechPark Square Commercial", "IT Office Parks", "https://techparksquare.co", "+91 95555 66778", "contact@techparksquare.co", "HITEC City, Hyderabad", 85000000.0, 110),
    ]
    cursor.executemany("""
        INSERT INTO companies (name, industry, website, phone, email, address, annual_revenue, employee_count)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, companies)

    # 3. Contacts
    contacts = [
        ("Ramesh", "Kumar", 1, "ramesh.k@prestigesquare.in", "+91 98765 43210", "Prospective Buyer", "Active", "Inquired about 1650 sq.ft 3BHK flat in Bangalore."),
        ("Ananya", "Roy", 2, "ananya.roy@greenvalley.com", "+91 98111 22334", "Prospective Buyer", "Active", "Interested in 2400 sq.ft villa plot on Airport Road."),
        ("Vikram", "Malhotra", 3, "vikram@malhotragroup.in", "+91 99222 33445", "High Net-Worth Investor", "Active", "Looking for 3200 sq.ft luxury penthouse in BKC."),
        ("Pooja", "Hegde", 4, "pooja.h@zenithhealth.org", "+91 96444 55667", "Commercial Lessee", "Active", "Needs 4500 sq.ft clinic space with dedicated parking."),
        ("Karthik", "Srinivasan", 5, "karthik.s@technova.co", "+91 95555 66778", "Property Investor", "Active", "Evaluating 1150 sq.ft 2BHK units for rental yields."),
    ]
    cursor.executemany("""
        INSERT INTO contacts (first_name, last_name, company_id, email, phone, title, status, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, contacts)

    # 4. Leads (With Phone, Email, Assigned Agent, Call Status & Follow-ups)
    # Agent 1 (ID 2), Agent 2 (ID 3)
    leads = [
        ("Ramesh Kumar", "+91 98765 43210", "ramesh.k@gmail.com", "Prestige Square 3BHK", 2, "New", "", "Fresh lead entered by admin. Inbounded for 1650 sq.ft 3BHK apartment inquiry.", 0, None, "Website", "High", 25000.0, 85),
        ("Ananya Roy", "+91 98111 22334", "ananya.roy@yahoo.com", "Green Valley Villa Plot", 2, "Connected", "2026-11-16 11:00", "Answered phone. Looking for 2400 sq.ft east-facing villa plot. Requested callback tomorrow 11 AM.", 1, "2026-11-15 10:30", "Referral", "High", 45000.0, 90),
        ("Vikram Malhotra", "+91 99222 33445", "vikram@malhotragroup.in", "Emerald Heights 4BHK Penthouse", 2, "Interested", "2026-11-17 15:30", "Interested in 3200 sq.ft luxury penthouse with terrace garden. Send floor plan and pricing brochure before call.", 2, "2026-11-15 11:15", "Property Expo", "High", 65000.0, 95),
        ("Suresh Patel", "+91 97333 44556", "suresh.patel@pateltrading.com", "Skyline Urban Retail", 2, "Not Interested", "", "Looking for ground floor retail space under 400 sq.ft only. Current units are 800+ sq.ft.", 1, "2026-11-14 16:45", "Cold Outreach", "Low", 12000.0, 20),
        ("Pooja Hegde", "+91 96444 55667", "pooja.h@zenithhealth.org", "TechPark Commercial Office", 3, "New", "", "Lead assigned by admin. Inquired about 4500 sq.ft warm-shell commercial clinic space.", 0, None, "Inbound", "Medium", 30000.0, 70),
        ("Karthik Srinivasan", "+91 95555 66778", "karthik.s@technova.co", "Prestige Square 2BHK", 3, "Connected", "2026-11-16 16:00", "Spoke briefly. Looking for 1150 sq.ft 2BHK for investment. Requested master plan PDF.", 1, "2026-11-15 12:00", "Website", "Medium", 38000.0, 75),
        ("Meera Nair", "+91 94666 77889", "meera.nair@nairconsulting.com", "Green Valley Lakeview Villa", 3, "Interested", "2026-11-18 10:30", "Site visit scheduled for weekend. Very keen on 2800 sq.ft 4BHK duplex villa.", 3, "2026-11-15 09:30", "Direct Inquiry", "High", 50000.0, 92),
        ("Dinesh Verma", "+91 93777 88990", "dinesh@vermaauto.in", "Emerald Heights 1BHK", 3, "Not Interested", "", "Looking for rental apartments only, not purchase.", 1, "2026-11-13 14:20", "Cold Outreach", "Low", 8000.0, 15),
    ]
    cursor.executemany("""
        INSERT INTO leads (name, phone, email, company, assigned_agent_id, status, followup_datetime, notes, call_count, last_called_at, source, priority, value, score)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, leads)

    # 5. Deals
    deals = [
        ("Sun Enterprises Core Suite", 1, 1, "Proposal Sent", 25000.0, "2026-11-30", 65, "Proposal sent to Ramesh Kumar."),
        ("Roy Logistics Route Tracker", 2, 2, "Demo / Meeting", 45000.0, "2026-12-10", 50, "Walkthrough scheduled with Ananya."),
        ("Malhotra Textiles Multi-License", 3, 3, "Negotiation", 65000.0, "2026-11-25", 85, "Contract redlines underway."),
        ("Zenith Healthcare Portal", 4, 4, "Discovery", 30000.0, "2026-12-15", 30, "Initial scoping with Pooja Hegde."),
        ("TechNova Cloud API Integration", 5, 5, "Closed Won", 38000.0, "2026-10-28", 100, "Signed and onboarding complete!"),
    ]
    cursor.executemany("""
        INSERT INTO deals (title, company_id, contact_id, stage, value, close_date, probability, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, deals)

    # 6. Tasks
    tasks = [
        ("Follow up call with Ananya Roy", "2026-11-16", "High", "Pending", "lead", 2, "Call at 11:00 AM regarding tracker demo."),
        ("Send quotation to Vikram Malhotra", "2026-11-16", "High", "Pending", "lead", 3, "Email enterprise quote before 3:30 PM call."),
        ("Call Karthik Srinivasan with Tech PDF", "2026-11-16", "Medium", "Pending", "lead", 6, "Review technical documentation over call."),
    ]
    cursor.executemany("""
        INSERT INTO tasks (title, due_date, priority, status, entity_type, entity_id, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, tasks)

    # 7. Activities
    activities = [
        ("lead", 2, "call", "Phone call with Ananya Roy", "Answered call, requested callback tomorrow at 11:00 AM."),
        ("lead", 3, "call", "Interested - Call with Vikram Malhotra", "Discussed requirements, customer requested pricing quotation."),
        ("lead", 7, "call", "Interested - Discussion with Meera Nair", "Agreed on terms. Follow-up scheduled for contract signing."),
    ]
    cursor.executemany("""
        INSERT INTO activities (entity_type, entity_id, activity_type, summary, details)
        VALUES (?, ?, ?, ?, ?)
    """, activities)

def reset_database(db_path: str = None) -> None:
    """Wipe all existing tables and re-seed clean telecalling & CRM data."""
    if db_path is None:
        db_path = get_db_path()
    
    with get_db(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = OFF;")
        tables = ["sessions", "users", "activities", "tasks", "deals", "leads", "contacts", "companies"]
        for table in tables:
            cursor.execute(f"DROP TABLE IF EXISTS {table};")
        cursor.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(SCHEMA_SQL)
        seed_data(conn)
