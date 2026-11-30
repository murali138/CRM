"""
SquareFeet CRM - Synchronization Utility
Syncs lead data and user accounts between the local environment and the Render.com cloud server.
"""
import os
import sys
import json
import argparse
import urllib.request
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crm_app.database import get_connection, init_db
from crm_app.repository import CRMRepository

DEFAULT_SERVER_URL = "https://squarefeet-crm.onrender.com"

def login_to_server(base_url, username, password):
    url = f"{base_url.rstrip('/')}/api/auth/login"
    payload = json.dumps({"username": username, "password": password}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
            return data.get("token")
    except Exception as e:
        print(f"[Error] Failed to login to server ({url}): {e}")
        return None

def pull_from_server(base_url, token):
    headers = {"Authorization": f"Bearer {token}"}
    
    # 1. Fetch leads
    req_leads = urllib.request.Request(f"{base_url}/api/telecalling/leads", headers=headers)
    with urllib.request.urlopen(req_leads, timeout=15) as r:
        server_leads = json.loads(r.read().decode("utf-8"))

    # 2. Fetch agents
    req_agents = urllib.request.Request(f"{base_url}/api/agents", headers=headers)
    with urllib.request.urlopen(req_agents, timeout=15) as r:
        server_agents = json.loads(r.read().decode("utf-8"))

    conn = get_connection()
    cursor = conn.cursor()

    # Sync agents
    synced_agents = 0
    for a in server_agents:
        cursor.execute("SELECT id FROM users WHERE username = ?", (a["username"],))
        row = cursor.fetchone()
        if not row:
            cursor.execute("""
                INSERT INTO users (username, password_hash, full_name, role)
                VALUES (?, ?, ?, 'agent')
            """, (a["username"], a.get("password_hash", ""), a["full_name"]))
            synced_agents += 1

    # Sync leads
    synced_leads = 0
    for l in server_leads:
        cursor.execute("SELECT id FROM leads WHERE id = ?", (l["id"],))
        existing = cursor.fetchone()
        if not existing:
            cursor.execute("""
                INSERT INTO leads (
                    id, name, phone, email, company, assigned_agent_id,
                    status, followup_datetime, notes, call_count, last_called_at,
                    source, priority, value, score
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                l["id"], l["name"], l["phone"], l.get("email", ""), l.get("company", ""),
                l.get("assigned_agent_id"), l.get("status", "New"), l.get("followup_datetime", ""),
                l.get("notes", ""), l.get("call_count", 0), l.get("last_called_at"),
                l.get("source", "Manual Entry"), l.get("priority", "Medium"),
                l.get("value", 0.0), l.get("score", 50)
            ))
            synced_leads += 1
        else:
            cursor.execute("""
                UPDATE leads SET
                    name = ?, phone = ?, email = ?, company = ?, assigned_agent_id = ?,
                    status = ?, followup_datetime = ?, notes = ?, call_count = ?, last_called_at = ?,
                    source = ?, priority = ?
                WHERE id = ?
            """, (
                l["name"], l["phone"], l.get("email", ""), l.get("company", ""),
                l.get("assigned_agent_id"), l.get("status", "New"), l.get("followup_datetime", ""),
                l.get("notes", ""), l.get("call_count", 0), l.get("last_called_at"),
                l.get("source", "Manual Entry"), l.get("priority", "Medium"),
                l["id"]
            ))
            synced_leads += 1

    conn.commit()

    # Save local CSV backup file
    repo = CRMRepository()
    backup_file = repo.save_local_backup()

    print(f"\n[+] Successfully pulled data from {base_url}:")
    print(f"    - Leads on server   : {len(server_leads)}")
    print(f"    - Agents on server  : {len(server_agents)}")
    print(f"    - Synced locally    : {synced_leads} leads, {synced_agents} new agents")
    print(f"    - Local backup file : {backup_file}\n")

def main():
    parser = argparse.ArgumentParser(description="Synchronize SquareFeet CRM between Local & Server")
    parser.add_argument("--server", default=DEFAULT_SERVER_URL, help="Server URL (default: Render production)")
    parser.add_argument("--user", default="admin", help="Admin username")
    parser.add_argument("--password", default="admin123", help="Admin password")
    args = parser.parse_args()

    init_db(seed_if_empty=True)

    print(f"Connecting to SquareFeet CRM Server: {args.server} ...")
    token = login_to_server(args.server, args.user, args.password)
    if not token:
        sys.exit(1)

    pull_from_server(args.server, token)

if __name__ == "__main__":
    main()
