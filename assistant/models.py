"""
Data structures and configuration models for the AI Assistant.
"""
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional
import time

@dataclass
class ToolCall:
    name: str
    args: Dict[str, Any]
    id: Optional[str] = None

@dataclass
class ToolResult:
    name: str
    result: Any
    call_id: Optional[str] = None
    is_error: bool = False

@dataclass
class ChatMessage:
    role: str  # 'user', 'model', 'system'
    content: str
    timestamp: float = field(default_factory=time.time)
    tool_calls: Optional[List[Dict[str, Any]]] = None
    tool_results: Optional[List[Dict[str, Any]]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChatMessage":
        return cls(
            role=data.get("role", "user"),
            content=data.get("content", ""),
            timestamp=data.get("timestamp", time.time()),
            tool_calls=data.get("tool_calls"),
            tool_results=data.get("tool_results")
        )

@dataclass
class AssistantConfig:
    provider: str = "gemini"  # 'gemini', 'ollama', 'openai'
    model: str = "gemini-2.5-flash"
    api_key: str = ""
    temperature: float = 0.7
    system_instruction: str = (
        "You are an intelligent, helpful, and versatile personal AI assistant fluent in both Tamil (தமிழ்) and English. "
        "If the user addresses you in Tamil, writes in Tamil script, or uses Tanglish, reply in fluent, natural, polite, "
        "and authentic Tamil (இயற்கையான மற்றும் மரியாதையான தமிழ்). "
        "You have access to tools for managing files, running Python code, taking persistent notes, "
        "and querying web information. Always be polite, concise, and proactive. "
        "When using tools, explain briefly what you are doing, and present results clearly."
    )
