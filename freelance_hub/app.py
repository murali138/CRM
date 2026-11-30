"""Application launcher for GigBridge Freelancing Platform."""
import argparse
import os
import sys
import webbrowser

# Allow running both as `python -m freelance_hub.app` and `python freelance_hub/app.py`
if __package__ is None or __package__ == "":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freelance_hub.server import create_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run GigBridge Freelancing Website")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")), help="Port (default 8080)")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open browser")
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}"
    print("=" * 64)
    print("  GigBridge — Dual-Portal Freelancing Platform & Live Chat")
    print(f"  Running at: {url}")
    print("  Demo Accounts:")
    print("    Hire Freelancer : client@gigbridge.io / client123")
    print("    Work Freelancer : freelancer@gigbridge.io / freelancer123")
    print("    Admin Console   : admin@gigbridge.io / admin123")
    print("  Press Ctrl+C to stop.")
    print("=" * 64)

    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down GigBridge server...")
        server.shutdown()


if __name__ == "__main__":
    main()
