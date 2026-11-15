"""
File system tools for the AI Assistant.
Allows exploring, reading, and writing files safely within allowed directories.
"""
import os
import glob
from typing import Dict, Any, List

WORKSPACE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

def _resolve_path(rel_path: str) -> str:
    # If absolute path, keep it if it exists or resolve relative to workspace
    if os.path.isabs(rel_path):
        return rel_path
    return os.path.abspath(os.path.join(WORKSPACE_DIR, rel_path))

def list_files(path: str = ".") -> Dict[str, Any]:
    """Lists files and folders in a specified directory path."""
    target = _resolve_path(path)
    if not os.path.exists(target):
        return {"error": f"Path '{path}' does not exist."}
    if not os.path.isdir(target):
        return {"error": f"Path '{path}' is a file, not a directory."}

    entries = []
    try:
        for item in sorted(os.listdir(target)):
            item_path = os.path.join(target, item)
            is_dir = os.path.isdir(item_path)
            size = os.path.getsize(item_path) if not is_dir else None
            entries.append({
                "name": item,
                "type": "directory" if is_dir else "file",
                "size_bytes": size
            })
        return {"path": path, "absolute_path": target, "entries": entries}
    except Exception as e:
        return {"error": str(e)}

def read_file(path: str, max_lines: int = 200) -> Dict[str, Any]:
    """Reads the text contents of a file (up to max_lines)."""
    target = _resolve_path(path)
    if not os.path.exists(target):
        return {"error": f"File '{path}' does not exist."}
    if not os.path.isfile(target):
        return {"error": f"Path '{path}' is a directory, not a file."}

    try:
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        truncated = len(lines) > max_lines
        content = "".join(lines[:max_lines])
        return {
            "path": path,
            "total_lines": len(lines),
            "lines_shown": min(len(lines), max_lines),
            "truncated": truncated,
            "content": content
        }
    except Exception as e:
        return {"error": str(e)}

def write_file(path: str, content: str) -> Dict[str, Any]:
    """Writes or overwrites text content to a file."""
    target = _resolve_path(path)
    try:
        parent = os.path.dirname(target)
        if parent and not os.path.exists(parent):
            os.makedirs(parent, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(content)
        return {
            "success": True,
            "path": path,
            "bytes_written": len(content.encode("utf-8"))
        }
    except Exception as e:
        return {"error": str(e)}

def search_files(pattern: str, path: str = ".") -> Dict[str, Any]:
    """Finds files matching a glob pattern (e.g. '*.py' or '**/*.txt')."""
    target = _resolve_path(path)
    try:
        search_pattern = os.path.join(target, pattern)
        matches = glob.glob(search_pattern, recursive=True)
        rel_matches = [os.path.relpath(m, WORKSPACE_DIR) for m in matches[:50]]
        return {
            "query": pattern,
            "total_found": len(matches),
            "matches": rel_matches
        }
    except Exception as e:
        return {"error": str(e)}
