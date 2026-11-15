"""
Lightweight, zero-dependency HTTP server with Server-Sent Events (SSE) for the AI Assistant Web UI.
"""
import os
import sys
import json
import urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from typing import Dict, Any

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from assistant.models import AssistantConfig
from assistant.core import AIAssistant
from assistant.memory import list_sessions, load_session, delete_session
from assistant.tools.notes_tools import list_notes

STATIC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "static"))
ENV_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))

def load_env_key() -> str:
    """Read GEMINI_API_KEY from environment or .env file."""
    if "GEMINI_API_KEY" in os.environ and os.environ["GEMINI_API_KEY"]:
        return os.environ["GEMINI_API_KEY"]
    if os.path.exists(ENV_FILE):
        try:
            with open(ENV_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("GEMINI_API_KEY=") and not line.startswith("#"):
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return ""

def save_env_key(key: str) -> None:
    """Save GEMINI_API_KEY to .env file."""
    lines = []
    found = False
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("GEMINI_API_KEY="):
                    lines.append(f'GEMINI_API_KEY="{key}"\n')
                    found = True
                else:
                    lines.append(line)
    if not found:
        lines.append(f'GEMINI_API_KEY="{key}"\n')
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.writelines(lines)
    os.environ["GEMINI_API_KEY"] = key

class AssistantServerHandler(SimpleHTTPRequestHandler):
    """Custom request handler serving static files and API endpoints."""

    def __init__(self, *args, assistant: AIAssistant = None, **kwargs):
        self.assistant = assistant
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def _send_json(self, status: int, data: Dict[str, Any]):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/status":
            has_key = bool(self.assistant.config.api_key)
            self._send_json(200, {
                "provider": self.assistant.config.provider,
                "model": self.assistant.config.model,
                "has_api_key": has_key,
                "active_session": self.assistant.session_id,
                "active_title": self.assistant.title,
                "temperature": self.assistant.config.temperature
            })
            return

        if path == "/api/sessions":
            sessions = list_sessions()
            self._send_json(200, {"sessions": sessions})
            return

        if path.startswith("/api/sessions/"):
            sess_id = path.split("/api/sessions/")[1]
            data = load_session(sess_id)
            if data:
                self.assistant.load_session_by_id(sess_id)
                self._send_json(200, data)
            else:
                self._send_json(404, {"error": "Session not found"})
            return

        if path == "/api/notes":
            notes_data = list_notes()
            self._send_json(200, notes_data)
            return

        if path == "/api/voices":
            from assistant.tts import AVAILABLE_VOICES
            self._send_json(200, {"voices": AVAILABLE_VOICES})
            return

        if path == "/api/custom-models":
            from assistant.custom_models import list_custom_models
            self._send_json(200, {"models": list_custom_models()})
            return

        # Default static file serving (index.html, etc.)
        if path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            payload = json.loads(body) if body else {}
        except Exception:
            payload = {}

        if path == "/api/config":
            if "custom_model_id" in payload:
                from assistant.custom_models import get_custom_model
                cm = get_custom_model(payload["custom_model_id"])
                if cm:
                    self.assistant.config.provider = cm.get("base_provider", "gemini")
                    self.assistant.config.model = cm.get("base_model", "gemini-2.5-flash")
                    self.assistant.config.system_instruction = cm.get("system_instruction", "")
                    self.assistant.config.temperature = float(cm.get("temperature", 0.7))
            api_key = payload.get("api_key")
            if api_key is not None:
                save_env_key(api_key)
                self.assistant.config.api_key = api_key
            if "model" in payload:
                self.assistant.config.model = payload["model"]
            if "provider" in payload:
                self.assistant.config.provider = payload["provider"]
            if "temperature" in payload:
                self.assistant.config.temperature = float(payload["temperature"])
            self.assistant.update_config()

            self._send_json(200, {
                "success": True,
                "has_api_key": bool(self.assistant.config.api_key),
                "model": self.assistant.config.model,
                "provider": self.assistant.config.provider
            })
            return

        if path == "/api/custom-models":
            from assistant.custom_models import save_custom_model
            from assistant.ollama_builder import build_ollama_model

            name = payload.get("name", "").strip()
            if not name:
                self._send_json(400, {"error": "Model name cannot be empty."})
                return

            base_provider = payload.get("base_provider", "gemini")
            if base_provider == "ollama" and payload.get("build_ollama", False):
                res = build_ollama_model(
                    model_name=name,
                    base_model=payload.get("base_model", "llama3"),
                    system_instruction=payload.get("system_instruction", ""),
                    temperature=float(payload.get("temperature", 0.7)),
                    voice=payload.get("voice", "ta-IN-PallaviNeural"),
                    icon=payload.get("icon", "🦙")
                )
                self._send_json(200, res)
                return

            saved = save_custom_model(payload)
            self._send_json(200, {"success": True, "model": saved})
            return

        if path == "/api/sessions/new":
            new_id = self.assistant.new_session()
            self._send_json(200, {"session_id": new_id, "title": "New Chat"})
            return

        if path == "/api/chat":
            # Server-Sent Events (SSE) streaming chat endpoint
            prompt = payload.get("message", "").strip()
            enable_tools = payload.get("enable_tools", True)
            if not prompt:
                self._send_json(400, {"error": "Message cannot be empty."})
                return

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

            try:
                for event in self.assistant.ask(prompt, enable_tools=enable_tools):
                    event_data = f"data: {json.dumps(event)}\n\n".encode("utf-8")
                    self.wfile.write(event_data)
                    self.wfile.flush()
            except (ConnectionResetError, BrokenPipeError):
                pass
            return

        if path == "/api/tts":
            text = payload.get("text", "").strip()
            voice = payload.get("voice")
            if not text:
                self._send_json(400, {"error": "Text cannot be empty."})
                return
            try:
                from assistant.tts import generate_speech_bytes
                audio_data = generate_speech_bytes(text, voice)
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(audio_data)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(audio_data)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        self._send_json(404, {"error": "Endpoint not found"})

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/sessions/"):
            sess_id = path.split("/api/sessions/")[1]
            success = delete_session(sess_id)
            if success:
                if self.assistant.session_id == sess_id:
                    self.assistant.new_session()
                self._send_json(200, {"success": True})
            else:
                self._send_json(404, {"error": "Session not found or could not be deleted."})
            return

        if path.startswith("/api/custom-models/"):
            cm_id = path.split("/api/custom-models/")[1]
            from assistant.custom_models import delete_custom_model
            success = delete_custom_model(cm_id)
            self._send_json(200, {"success": success})
            return

        self._send_json(404, {"error": "Endpoint not found"})

def create_server(host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    api_key = load_env_key()
    config = AssistantConfig(api_key=api_key)
    assistant = AIAssistant(config=config)

    def handler_factory(*args, **kwargs):
        return AssistantServerHandler(*args, assistant=assistant, **kwargs)

    return ThreadingHTTPServer((host, port), handler_factory)

def run_server(host: str = "127.0.0.1", port: int = 8000):
    server = create_server(host, port)
    print(f"==================================================")
    print(f"🤖 AI Assistant Web Server running at:")
    print(f"👉 http://{host}:{port}")
    print(f"==================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()

if __name__ == "__main__":
    run_server()
