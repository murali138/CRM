"""
Main entry point for the AI Assistant.
Launches the Web UI (default) or the CLI mode.
"""
import sys
import argparse
import webbrowser
import threading
import time

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

def main():
    parser = argparse.ArgumentParser(description="Personal AI Assistant")
    parser.add_argument("--cli", action="store_true", help="Launch in interactive terminal CLI mode")
    parser.add_argument("--port", type=int, default=8000, help="Port for the Web UI (default: 8000)")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host address (default: 127.0.0.1)")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open the browser")
    args = parser.parse_args()

    if args.cli:
        from cli import run_cli
        run_cli()
    else:
        from web.server import create_server
        server = create_server(args.host, args.port)
        url = f"http://{args.host}:{args.port}"
        print("=" * 60)
        print("🤖 Personal AI Assistant is running!")
        print(f"👉 Open in browser: {url}")
        print("💡 Use Ctrl+C to stop the server")
        print("=" * 60)

        if not args.no_browser:
            def open_browser():
                time.sleep(0.8)
                webbrowser.open(url)
            threading.Thread(target=open_browser, daemon=True).start()

        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down AI Assistant...")
            server.server_close()

if __name__ == "__main__":
    main()
