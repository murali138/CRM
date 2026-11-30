"""
Migration script to initialize schema on Turso Cloud and populate existing CRM data.
"""
import urllib.request
import json
import sqlite3
import os

TURSO_URL = "https://squarefeet-crm-murali138.aws-ap-south-1.turso.io/v2/pipeline"
TURSO_TOKEN = "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9.eyJhIjoicnciLCJpYXQiOjE3OTYwNTI2MDEsImlkIjoiMDFhMjJkMTMtMTMwMS03MGYwLTgwZDgtZGY4NWRjYTNkMjhkIiwia2lkIjoiazBNRjNWcE43WE1uQmFseWpUWFRtQXJ0TmZlNWxZcHoyZFhYdmFNdEFwQSIsInJpZCI6ImRhY2Y1YzNkLThkYTEtNDEwZS04MDhkLWQ2ZWY5NTQzNmQyZiJ9.gho1adc__BakfVbNjNTyM5DPbxK2GvC5VPbkUWe2XMZqwkfOt2_ILeF3_XQ9F_MgsfwCdEWpoRoFBqR10LhDCw"

def execute_turso(statements):
    """Execute a list of SQL statement dicts on Turso pipeline."""
    requests = []
    for stmt in statements:
        if isinstance(stmt, str):
            requests.append({"type": "execute", "stmt": {"sql": stmt}})
        elif isinstance(stmt, dict):
            requests.append({"type": "execute", "stmt": stmt})

    payload = json.dumps({"requests": requests}).encode("utf-8")
    req = urllib.request.Request(
        TURSO_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {TURSO_TOKEN}"
        }
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode())
        for i, r in enumerate(res.get("results", [])):
            if r.get("type") == "error":
                raise RuntimeError(f"Error in stmt {i}: {r.get('error', {}).get('message')}")
        return res

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'agent',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );""",
    """CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );""",
    """CREATE TABLE IF NOT EXISTS companies (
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
    );""",
    """CREATE TABLE IF NOT EXISTS contacts (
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
    );""",
    """CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT NOT NULL DEFAULT '',
        email TEXT DEFAULT '',
        company TEXT DEFAULT '',
        assigned_agent_id INTEGER,
        status TEXT DEFAULT 'New',
        followup_datetime TEXT DEFAULT '',
        notes TEXT DEFAULT '',
        call_count INTEGER DEFAULT 0,
        last_called_at TIMESTAMP,
        source TEXT DEFAULT 'Manual Entry',
        priority TEXT DEFAULT 'Medium',
        value REAL DEFAULT 0.0,
        score INTEGER DEFAULT 50,
        converted_contact_id INTEGER,
        converted_deal_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (assigned_agent_id) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY (converted_contact_id) REFERENCES contacts(id) ON DELETE SET NULL,
        FOREIGN KEY (converted_deal_id) REFERENCES deals(id) ON DELETE SET NULL
    );""",
    """CREATE TABLE IF NOT EXISTS deals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        company_id INTEGER,
        contact_id INTEGER,
        stage TEXT NOT NULL DEFAULT 'Discovery',
        value REAL NOT NULL DEFAULT 0.0,
        close_date TEXT DEFAULT '',
        probability INTEGER DEFAULT 50,
        notes TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE SET NULL,
        FOREIGN KEY (contact_id) REFERENCES contacts(id) ON DELETE SET NULL
    );""",
    """CREATE TABLE IF NOT EXISTS tasks (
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
    );""",
    """CREATE TABLE IF NOT EXISTS activities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_type TEXT NOT NULL,
        entity_id INTEGER NOT NULL,
        activity_type TEXT NOT NULL,
        summary TEXT NOT NULL,
        details TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );""",
    "CREATE INDEX IF NOT EXISTS idx_leads_agent ON leads(assigned_agent_id);",
    "CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);",
    "CREATE INDEX IF NOT EXISTS idx_leads_followup ON leads(followup_datetime);",
    "CREATE INDEX IF NOT EXISTS idx_contacts_company ON contacts(company_id);",
    "CREATE INDEX IF NOT EXISTS idx_deals_company ON deals(company_id);",
    "CREATE INDEX IF NOT EXISTS idx_deals_stage ON deals(stage);",
    "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);",
    "CREATE INDEX IF NOT EXISTS idx_activities_entity ON activities(entity_type, entity_id);"
]

def main():
    print("1. Creating Turso Cloud database schema...")
    execute_turso(SCHEMA_STATEMENTS)
    print("✓ Schema and indexes created successfully in Turso Cloud!")

    # 2. Read local data
    db_path = os.path.join("crm_app", "data", "crm.db")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    users = [dict(r) for r in cur.execute("SELECT * FROM users").fetchall()]
    leads = [dict(r) for r in cur.execute("SELECT * FROM leads").fetchall()]
    sessions = [dict(r) for r in cur.execute("SELECT * FROM sessions").fetchall()]
    activities = [dict(r) for r in cur.execute("SELECT * FROM activities").fetchall()]
    tasks = [dict(r) for r in cur.execute("SELECT * FROM tasks").fetchall()]
    conn.close()

    print(f"2. Migrating {len(users)} users, {len(leads)} leads, {len(sessions)} sessions to Turso...")

    # Helper to convert python value to Turso Hrana v2 arg
    def to_arg(val):
        if val is None:
            return {"type": "null"}
        if isinstance(val, bool):
            return {"type": "integer", "value": "1" if val else "0"}
        if isinstance(val, int):
            return {"type": "integer", "value": str(val)}
        if isinstance(val, float):
            return {"type": "float", "value": val}
        return {"type": "text", "value": str(val)}

    data_stmts = []

    # Users
    for u in users:
        data_stmts.append({
            "sql": "INSERT OR REPLACE INTO users (id, username, password_hash, full_name, role, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            "args": [to_arg(u["id"]), to_arg(u["username"]), to_arg(u["password_hash"]), to_arg(u["full_name"]), to_arg(u["role"]), to_arg(u.get("created_at"))]
        })

    # Sessions
    for s in sessions:
        data_stmts.append({
            "sql": "INSERT OR REPLACE INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            "args": [to_arg(s["token"]), to_arg(s["user_id"]), to_arg(s.get("created_at"))]
        })

    # Leads
    for l in leads:
        data_stmts.append({
            "sql": """INSERT OR REPLACE INTO leads (
                id, name, phone, email, company, assigned_agent_id, status,
                followup_datetime, notes, call_count, last_called_at, source,
                priority, value, score, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            "args": [
                to_arg(l["id"]), to_arg(l["name"]), to_arg(l["phone"]), to_arg(l["email"]),
                to_arg(l["company"]), to_arg(l["assigned_agent_id"]), to_arg(l["status"]),
                to_arg(l.get("followup_datetime", "")), to_arg(l.get("notes", "")),
                to_arg(l.get("call_count", 0)), to_arg(l.get("last_called_at")),
                to_arg(l.get("source", "Excel Import")), to_arg(l.get("priority", "Medium")),
                to_arg(l.get("value", 0.0)), to_arg(l.get("score", 50)),
                to_arg(l.get("created_at")), to_arg(l.get("updated_at"))
            ]
        })

    # Activities
    for a in activities:
        data_stmts.append({
            "sql": "INSERT OR REPLACE INTO activities (id, entity_type, entity_id, activity_type, summary, details, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            "args": [to_arg(a["id"]), to_arg(a["entity_type"]), to_arg(a["entity_id"]), to_arg(a["activity_type"]), to_arg(a["summary"]), to_arg(a["details"]), to_arg(a.get("created_at"))]
        })

    # Tasks
    for t in tasks:
        data_stmts.append({
            "sql": "INSERT OR REPLACE INTO tasks (id, title, due_date, priority, status, entity_type, entity_id, notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            "args": [to_arg(t["id"]), to_arg(t["title"]), to_arg(t["due_date"]), to_arg(t["priority"]), to_arg(t["status"]), to_arg(t["entity_type"]), to_arg(t["entity_id"]), to_arg(t["notes"]), to_arg(t.get("created_at")), to_arg(t.get("updated_at"))]
        })

    # Send in chunks of 50 to avoid request body size limits
    chunk_size = 50
    for i in range(0, len(data_stmts), chunk_size):
        chunk = data_stmts[i:i+chunk_size]
        execute_turso(chunk)
        print(f"Migrated batch {i+1} to {min(i+chunk_size, len(data_stmts))}...")

    print("✓ All records successfully migrated into Turso Cloud Database!")

    # Verify count on Turso
    verify_res = execute_turso([
        {"sql": "SELECT COUNT(*) as count FROM users"},
        {"sql": "SELECT COUNT(*) as count FROM leads"}
    ])
    user_count = verify_res["results"][0]["response"]["result"]["rows"][0][0]["value"]
    lead_count = verify_res["results"][1]["response"]["result"]["rows"][0][0]["value"]
    print(f"Verification from Turso Cloud: {user_count} users, {lead_count} leads live in Turso.")

if __name__ == "__main__":
    main()
