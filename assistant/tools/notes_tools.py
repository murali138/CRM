"""
Persistent notes and memory tools for the AI Assistant.
Saves notes, reminders, and user preferences into a local JSON store.
"""
import os
import json
import time
from typing import Dict, Any, List, Optional

NOTES_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "notes.json"))

def _load_notes() -> List[Dict[str, Any]]:
    if not os.path.exists(NOTES_FILE):
        return []
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def _save_notes(notes: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(NOTES_FILE), exist_ok=True)
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(notes, f, indent=2, ensure_ascii=False)

def add_note(title: str, content: str, tags: Optional[List[str]] = None) -> Dict[str, Any]:
    """Adds a new persistent note or reminder to the assistant's memory."""
    notes = _load_notes()
    note_id = str(int(time.time() * 1000))
    created_at = time.strftime("%Y-%m-%d %H:%M:%S")

    new_note = {
        "id": note_id,
        "title": title,
        "content": content,
        "tags": tags or [],
        "created_at": created_at,
        "updated_at": created_at
    }
    notes.insert(0, new_note)
    _save_notes(notes)
    return {"success": True, "note": new_note}

def list_notes(tag: Optional[str] = None) -> Dict[str, Any]:
    """Lists all saved notes, optionally filtered by tag."""
    notes = _load_notes()
    if tag:
        tag_lower = tag.lower()
        notes = [n for n in notes if any(tag_lower == t.lower() for t in n.get("tags", []))]
    return {"count": len(notes), "notes": notes}

def search_notes(query: str) -> Dict[str, Any]:
    """Searches notes by matching query in title or content."""
    notes = _load_notes()
    q = query.lower()
    matches = [
        n for n in notes
        if q in n.get("title", "").lower() or q in n.get("content", "").lower()
    ]
    return {"query": query, "count": len(matches), "matches": matches}

def delete_note(note_id: str) -> Dict[str, Any]:
    """Deletes a note by its unique ID."""
    notes = _load_notes()
    initial_count = len(notes)
    notes = [n for n in notes if n.get("id") != str(note_id)]
    if len(notes) < initial_count:
        _save_notes(notes)
        return {"success": True, "message": f"Note {note_id} deleted."}
    return {"success": False, "error": f"Note with ID {note_id} not found."}
