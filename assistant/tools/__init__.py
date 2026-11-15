"""
Tool registry and schema declarations for the AI Assistant.
"""
from typing import Dict, Any, Callable
from .file_tools import list_files, read_file, write_file, search_files
from .code_runner import execute_python_code
from .notes_tools import add_note, list_notes, search_notes, delete_note
from .system_tools import get_system_info, fetch_webpage

# Mapping from function name to actual Python callable
TOOL_REGISTRY: Dict[str, Callable[..., Any]] = {
    "list_files": list_files,
    "read_file": read_file,
    "write_file": write_file,
    "search_files": search_files,
    "execute_python_code": execute_python_code,
    "add_note": add_note,
    "list_notes": list_notes,
    "search_notes": search_notes,
    "delete_note": delete_note,
    "get_system_info": get_system_info,
    "fetch_webpage": fetch_webpage,
}

# Declarations in Gemini API format
GEMINI_TOOL_DECLARATIONS = [
    {
        "name": "list_files",
        "description": "Lists files and directories in a given folder relative to workspace or absolute path.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "path": {"type": "STRING", "description": "Directory path to inspect (defaults to '.')."}
            }
        }
    },
    {
        "name": "read_file",
        "description": "Reads text contents of a file.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "path": {"type": "STRING", "description": "Relative or absolute file path to read."},
                "max_lines": {"type": "INTEGER", "description": "Maximum number of lines to read (default 200)."}
            },
            "required": ["path"]
        }
    },
    {
        "name": "write_file",
        "description": "Writes or overwrites text content to a file in the workspace.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "path": {"type": "STRING", "description": "Path to the file to create or update."},
                "content": {"type": "STRING", "description": "Content string to write into the file."}
            },
            "required": ["path", "content"]
        }
    },
    {
        "name": "search_files",
        "description": "Searches for files matching a glob pattern (e.g. '*.py', '**/*.txt').",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "pattern": {"type": "STRING", "description": "Glob pattern to match files against."},
                "path": {"type": "STRING", "description": "Starting directory path (default '.')."}
            },
            "required": ["pattern"]
        }
    },
    {
        "name": "execute_python_code",
        "description": "Executes a Python code snippet or math calculation and returns stdout/stderr and evaluated result.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "code": {"type": "STRING", "description": "Valid Python code snippet to run."}
            },
            "required": ["code"]
        }
    },
    {
        "name": "add_note",
        "description": "Saves a persistent note or reminder into the assistant's memory.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING", "description": "Short title or topic for the note."},
                "content": {"type": "STRING", "description": "Detailed text content of the note."},
                "tags": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "Optional list of tags for categorizing the note."
                }
            },
            "required": ["title", "content"]
        }
    },
    {
        "name": "list_notes",
        "description": "Lists saved notes from memory, optionally filtered by tag.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "tag": {"type": "STRING", "description": "Optional tag filter."}
            }
        }
    },
    {
        "name": "search_notes",
        "description": "Searches saved notes by keywords in title or content.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "query": {"type": "STRING", "description": "Search keyword or phrase."}
            },
            "required": ["query"]
        }
    },
    {
        "name": "delete_note",
        "description": "Deletes a saved note by its ID.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "note_id": {"type": "STRING", "description": "Unique ID of the note to delete."}
            },
            "required": ["note_id"]
        }
    },
    {
        "name": "get_system_info",
        "description": "Retrieves the current date, time, operating system, and hardware details.",
        "parameters": {
            "type": "OBJECT",
            "properties": {}
        }
    },
    {
        "name": "fetch_webpage",
        "description": "Fetches a webpage from a public URL and returns extracted readable text.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "url": {"type": "STRING", "description": "The URL to fetch."}
            },
            "required": ["url"]
        }
    }
]

def execute_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Executes a tool from the registry safely."""
    if name not in TOOL_REGISTRY:
        return {"error": f"Tool '{name}' is not recognized."}
    try:
        fn = TOOL_REGISTRY[name]
        return fn(**args)
    except TypeError as te:
        return {"error": f"Invalid arguments for '{name}': {str(te)}"}
    except Exception as e:
        return {"error": f"Error executing tool '{name}': {str(e)}"}
