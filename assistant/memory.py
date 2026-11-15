"""
Conversation session and memory persistence.
Stores chat sessions as JSON in a local sessions directory.
"""
import os
import json
import time
from typing import List, Dict, Any, Optional
from .models import ChatMessage

SESSIONS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "sessions"))

def _ensure_dir():
    os.makedirs(SESSIONS_DIR, exist_ok=True)

def list_sessions() -> List[Dict[str, Any]]:
    """Lists all saved chat sessions with metadata."""
    _ensure_dir()
    sessions = []
    for filename in sorted(os.listdir(SESSIONS_DIR), reverse=True):
        if filename.endswith(".json"):
            filepath = os.path.join(SESSIONS_DIR, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                sessions.append({
                    "id": data.get("id", filename[:-5]),
                    "title": data.get("title", "Untitled Chat"),
                    "updated_at": data.get("updated_at", 0),
                    "message_count": len(data.get("messages", []))
                })
            except Exception:
                continue
    # Sort by most recently updated
    sessions.sort(key=lambda s: s.get("updated_at", 0), reverse=True)
    return sessions

def load_session(session_id: str) -> Optional[Dict[str, Any]]:
    """Loads session data including messages."""
    _ensure_dir()
    filepath = os.path.join(SESSIONS_DIR, f"{session_id}.json")
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def save_session(session_id: str, title: str, messages: List[ChatMessage]) -> None:
    """Saves session messages and metadata."""
    _ensure_dir()
    filepath = os.path.join(SESSIONS_DIR, f"{session_id}.json")

    # If title is generic or empty, derive from first user message
    if not title or title == "New Chat":
        for m in messages:
            if m.role == "user" and m.content.strip():
                clean_text = m.content.strip().split("\n")[0][:40]
                title = clean_text + ("..." if len(m.content.strip()) > 40 else "")
                break

    data = {
        "id": session_id,
        "title": title or "Chat Session",
        "updated_at": time.time(),
        "messages": [m.to_dict() for m in messages]
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def delete_session(session_id: str) -> bool:
    """Deletes a session file."""
    _ensure_dir()
    filepath = os.path.join(SESSIONS_DIR, f"{session_id}.json")
    if os.path.exists(filepath):
        try:
            os.remove(filepath)
            return True
        except Exception:
            return False
    return False
