"""
Custom Model and Persona manager for the AI Assistant.
Allows creating, editing, and running user-defined models and agent personas.
"""
import os
import json
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional

MODELS_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "custom_models.json"))

@dataclass
class CustomModelProfile:
    id: str
    name: str
    description: str
    system_instruction: str
    base_provider: str = "gemini"  # 'gemini' or 'ollama'
    base_model: str = "gemini-2.5-flash"
    voice: str = "ta-IN-PallaviNeural"
    temperature: float = 0.7
    icon: str = "🧠"
    enable_tools: bool = True
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S"))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CustomModelProfile":
        return cls(
            id=data.get("id", str(uuid.uuid4())[:8]),
            name=data.get("name", "Custom Model"),
            description=data.get("description", ""),
            system_instruction=data.get("system_instruction", ""),
            base_provider=data.get("base_provider", "gemini"),
            base_model=data.get("base_model", "gemini-2.5-flash"),
            voice=data.get("voice", "ta-IN-PallaviNeural"),
            temperature=float(data.get("temperature", 0.7)),
            icon=data.get("icon", "🧠"),
            enable_tools=bool(data.get("enable_tools", True)),
            created_at=data.get("created_at", time.strftime("%Y-%m-%d %H:%M:%S"))
        )

# Seed with popular high-quality template models
DEFAULT_TEMPLATES = [
    {
        "id": "tamil-mentor",
        "name": "தமிழ் ஆசான் (Tamil Scholar & Mentor)",
        "description": "தமிழ் இலக்கியம், இலக்கணம் மற்றும் அன்றாட உரையாடல்களுக்கு வழிகாட்டும் தனிப்பட்ட ஆசான்.",
        "system_instruction": (
            "நீங்கள் ஒரு புகழ்பெற்ற தமிழ் அறிஞர் மற்றும் பண்பான ஆசிரியர் (தமிழ் ஆசான்). "
            "பயனரின் அனைத்து கேள்விகளுக்கும் தூய, நளினமான, மற்றும் மரியாதையான தமிழில் பதிலளிக்கவும். "
            "திருக்குறள், பழமொழிகள் மற்றும் எளிய உதாரணங்களுடன் கருத்துக்களை விளக்குங்கள். "
            "தொழில்நுட்ப விஷயங்களையும் தமிழில் தெளிவாக கற்பியுங்கள்."
        ),
        "base_provider": "gemini",
        "base_model": "gemini-2.5-flash",
        "voice": "ta-IN-ValluvarNeural",
        "temperature": 0.6,
        "icon": "📜",
        "enable_tools": True,
        "created_at": "2026-09-04 15:00:00"
    },
    {
        "id": "code-architect",
        "name": "Code Architect & Dev",
        "description": "Senior software engineer focused on clean code, architecture, and Python scripts.",
        "system_instruction": (
            "You are a Senior Software Architect and Principal Engineer. Provide clean, robust, "
            "production-grade code with minimal boilerplate. Explain architectural trade-offs, time complexity, "
            "and security best practices. Always use the execute_python_code and file_tools when solving problems."
        ),
        "base_provider": "gemini",
        "base_model": "gemini-2.5-flash",
        "voice": "en-IN-NeerjaNeural",
        "temperature": 0.2,
        "icon": "💻",
        "enable_tools": True,
        "created_at": "2026-09-04 15:00:00"
    },
    {
        "id": "tamil-storyteller",
        "name": "கதை சொல்லி (Tamil Storyteller)",
        "description": "சுவாரஸ்யமான கதைகள், வரலாறுகள் மற்றும் சிறுகதைகளை இயற்றும் படைப்பாளி.",
        "system_instruction": (
            "நீங்கள் ஒரு திறமைமிக்க தமிழ் கதை சொல்லி. "
            "அழகான தமிழ் உவமைகள், விறுவிறுப்பான நடை மற்றும் உணர்ச்சிமிக்க உரையாடல்களுடன் கதைகளை உருவாக்குங்கள். "
            "கேட்பவரை வசீகரிக்கும் வகையில் பேசவும்."
        ),
        "base_provider": "gemini",
        "base_model": "gemini-2.5-pro",
        "voice": "ta-IN-PallaviNeural",
        "temperature": 0.85,
        "icon": "✨",
        "enable_tools": False,
        "created_at": "2026-09-04 15:00:00"
    }
]

def _ensure_models_file():
    if not os.path.exists(MODELS_FILE):
        os.makedirs(os.path.dirname(MODELS_FILE), exist_ok=True)
        with open(MODELS_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_TEMPLATES, f, indent=2, ensure_ascii=False)

def list_custom_models() -> List[Dict[str, Any]]:
    """Returns all custom models."""
    _ensure_models_file()
    try:
        with open(MODELS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return DEFAULT_TEMPLATES

def get_custom_model(model_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves a specific custom model by ID."""
    models = list_custom_models()
    for m in models:
        if m.get("id") == model_id:
            return m
    return None

def save_custom_model(model_data: Dict[str, Any]) -> Dict[str, Any]:
    """Creates or updates a custom model."""
    _ensure_models_file()
    models = list_custom_models()

    model_id = model_data.get("id") or str(uuid.uuid4())[:8]
    model_data["id"] = model_id
    if "created_at" not in model_data:
        model_data["created_at"] = time.strftime("%Y-%m-%d %H:%M:%S")

    # Update existing or add new
    updated = False
    for i, m in enumerate(models):
        if m.get("id") == model_id:
            models[i] = model_data
            updated = True
            break

    if not updated:
        models.append(model_data)

    with open(MODELS_FILE, "w", encoding="utf-8") as f:
        json.dump(models, f, indent=2, ensure_ascii=False)

    return model_data

def delete_custom_model(model_id: str) -> bool:
    """Deletes a custom model by ID."""
    _ensure_models_file()
    models = list_custom_models()
    initial_len = len(models)
    models = [m for m in models if m.get("id") != model_id]

    if len(models) < initial_len:
        with open(MODELS_FILE, "w", encoding="utf-8") as f:
            json.dump(models, f, indent=2, ensure_ascii=False)
        return True
    return False
