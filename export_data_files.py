"""
Export script to fetch current leads and agent details from SquareFeet CRM server
and create clean CSV files formatted for Microsoft Excel with UTF-8 BOM encoding.
Also synchronizes local SQLite database and backup files.
"""
import urllib.request
import json
import csv
import os
import sqlite3
import hashlib

BASE_URL = "https://squarefeet-crm.onrender.com"

def main():
    print(f"Connecting to {BASE_URL}...")
    
    # 1. Login as Admin
    login_payload = json.dumps({"username": "admin", "password": "admin123"}).encode()
    login_req = urllib.request.Request(
        f"{BASE_URL}/api/auth/login",
        data=login_payload,
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(login_req, timeout=20) as resp:
        token = json.loads(resp.read().decode())["token"]
        auth_headers = {"Authorization": f"Bearer {token}"}

    # 2. Fetch Leads
    leads_req = urllib.request.Request(f"{BASE_URL}/api/telecalling/leads", headers=auth_headers)
    with urllib.request.urlopen(leads_req, timeout=20) as resp:
        leads = json.loads(resp.read().decode())

    # 3. Fetch Agents
    agents_req = urllib.request.Request(f"{BASE_URL}/api/agents", headers=auth_headers)
    with urllib.request.urlopen(agents_req, timeout=20) as resp:
        agents = json.loads(resp.read().decode())

    print(f"Retrieved {len(leads)} leads and {len(agents)} agents.")

    # 4. Generate current_leads.csv
    leads_file = os.path.abspath("current_leads.csv")
    with open(leads_file, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Lead ID",
            "Customer Name",
            "Mobile Number",
            "Email Address",
            "Property Inquiry / Project",
            "Assigned Telecaller",
            "Call Status",
            "Priority",
            "Lead Source",
            "Follow-up Date Time",
            "Total Calls",
            "Last Called At",
            "Notes",
            "Created Date"
        ])
        for l in leads:
            assigned = l.get("assigned_agent_name") or l.get("assigned_agent_username") or "Unassigned"
            writer.writerow([
                l.get("id", ""),
                l.get("name", ""),
                l.get("phone", ""),
                l.get("email", ""),
                l.get("company", ""),
                assigned,
                l.get("status", "New"),
                l.get("priority", "Medium"),
                l.get("source", "Manual Entry"),
                l.get("followup_datetime", ""),
                l.get("call_count", 0),
                l.get("last_called_at") or "Never",
                l.get("notes", ""),
                l.get("created_at", "")
            ])
    print(f"Successfully generated: {leads_file} ({len(leads)} leads)")

    # 5. Generate agent_details.csv
    agents_file = os.path.abspath("agent_details.csv")
    with open(agents_file, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Agent ID",
            "Full Name",
            "Login Username",
            "Role",
            "Assigned Leads Count",
            "Total Calls Completed",
            "Interested Leads",
            "Registered Date",
            "Account Status"
        ])
        for a in agents:
            writer.writerow([
                a.get("id", ""),
                a.get("full_name", ""),
                f"@{a.get('username', '')}",
                a.get("role", "agent").upper(),
                a.get("assigned_leads_count", 0),
                a.get("total_calls_made", 0),
                a.get("interested_count", 0),
                a.get("created_at", ""),
                "Active"
            ])
    print(f"Successfully generated: {agents_file} ({len(agents)} agents)")

    # 6. Synchronize local SQLite database
    db_path = os.path.join("crm_app", "data", "crm.db")
    if os.path.exists(db_path):
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()

        # Sync agents into users table
        for a in agents:
            cur.execute("SELECT id FROM users WHERE username = ?", (a["username"],))
            if not cur.fetchone():
                pwd_hash = hashlib.sha256("agent123".encode("utf-8")).hexdigest()
                cur.execute(
                    "INSERT INTO users (id, username, password_hash, full_name, role, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (a["id"], a["username"], pwd_hash, a["full_name"], a["role"], a.get("created_at", ""))
                )

        # Sync leads
        cur.execute("DELETE FROM leads")
        for l in leads:
            cur.execute("""
                INSERT OR REPLACE INTO leads (
                    id, name, phone, email, company, assigned_agent_id, status,
                    followup_datetime, notes, call_count, last_called_at, source,
                    priority, value, score, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                l.get("id"), l.get("name"), l.get("phone"), l.get("email"), l.get("company"),
                l.get("assigned_agent_id"), l.get("status", "New"), l.get("followup_datetime", ""),
                l.get("notes", ""), l.get("call_count", 0), l.get("last_called_at"),
                l.get("source", "Excel Import"), l.get("priority", "Medium"),
                l.get("value", 0.0), l.get("score", 50), l.get("created_at"), l.get("updated_at")
            ))

        conn.commit()
        conn.close()
        print(f"Synchronized local database at: {db_path}")

    # 7. Synchronize leads_backup.csv
    backup_csv = os.path.join("crm_app", "data", "leads_backup.csv")
    with open(backup_csv, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([
            "Customer Name", "Mobile Number", "Email Address", "Property Inquiry",
            "Assigned Telecaller", "Call Status", "Priority", "Lead Source",
            "Follow-up Date Time", "Notes"
        ])
        for l in leads:
            writer.writerow([
                l.get("name", ""),
                l.get("phone", ""),
                l.get("email", ""),
                l.get("company", ""),
                l.get("assigned_agent_name", "") or l.get("assigned_agent_username", ""),
                l.get("status", "New"),
                l.get("priority", "Medium"),
                l.get("source", "Excel Import"),
                l.get("followup_datetime", ""),
                l.get("notes", "")
            ])
    print(f"Synchronized local backup at: {backup_csv}")

if __name__ == "__main__":
    main()
