"""
Main application launcher for the TeleCall CRM web application.
"""
import os
import sys
import argparse
import webbrowser
import threading

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Add parent dir to sys.path so crm_app package imports resolve correctly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from crm_app.database import init_db, reset_database, get_db_path, is_turso_configured, get_turso_credentials
from crm_app.server import run_server

import signal

def get_local_ip():
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "10.44.134.189"

def main():
    default_port = int(os.environ.get("PORT", "8050"))
    default_host = os.environ.get("HOST", "0.0.0.0")

    parser = argparse.ArgumentParser(description="Launch SquareFeet CRM Web Application")
    parser.add_argument("--port", type=int, default=default_port, help=f"Port to run the CRM server on (default: {default_port})")
    parser.add_argument("--host", type=str, default=default_host, help=f"Host interface to bind to (default: {default_host})")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open the browser on launch")
    parser.add_argument("--reset-db", action="store_true", help="Reset database with fresh seed demo fixtures before starting")
    
    args = parser.parse_args()
    db_path = os.environ.get("DATABASE_PATH") or (None if is_turso_configured() else get_db_path())

    if args.reset_db:
        print("[CRM] Resetting database to clean production state...")
        reset_database(db_path)
    else:
        init_db(db_path, seed_if_empty=True)

    local_url = f"http://localhost:{args.port}"
    wifi_ip = get_local_ip()
    wifi_url = f"http://{wifi_ip}:{args.port}"

    print("=" * 64)
    print("   [+] SQUAREFEET CRM - REAL ESTATE LEADS & CALLING PORTAL")
    print("=" * 64)
    print(f" * Server Binding     : {args.host}:{args.port}")
    print(f" * Local PC URL       : {local_url}")
    print(f" * Mobile / Wi-Fi URL : {wifi_url}")
    print(f" * APK Download URL   : {wifi_url}/squarefeet-crm.apk")
    if is_turso_configured():
        t_url, _ = get_turso_credentials()
        print(f" * Database Engine    : Turso Cloud SQL (LibSQL)")
        print(f" * Database Endpoint  : {t_url}")
    else:
        print(f" * Database Engine    : Local SQLite")
        print(f" * Database Location  : {db_path}")
    print(f" * Administrator      : admin / admin123")
    print("=" * 64)
    print(" Press Ctrl+C in this console to shut down the server.\n")

    # In container or production headless environments, skip browser
    is_prod = bool(os.environ.get("PORT")) or os.environ.get("ENVIRONMENT") == "production"
    if not args.no_browser and not is_prod:
        # Delay browser open slightly so server is ready to accept requests
        threading.Timer(0.8, lambda: webbrowser.open(local_url)).start()

    server = run_server(host=args.host, port=args.port, db_path=db_path)

    # Graceful shutdown handler for containers (Docker SIGTERM)
    def shutdown_handler(signum, frame):
        print(f"\n[CRM] Received signal {signum}. Shutting down CRM server gracefully...")
        threading.Thread(target=server.shutdown).start()

    try:
        signal.signal(signal.SIGTERM, shutdown_handler)
    except Exception:
        pass  # Windows may not support SIGTERM in all contexts

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[CRM] Shutting down CRM server gracefully. Goodbye!")
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
