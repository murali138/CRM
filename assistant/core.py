"""
Core Agent loop and conversation orchestrator for the AI Assistant.
Coordinates memory, tool execution, and LLM interaction.
"""
import time
import uuid
from typing import List, Dict, Any, Generator, Optional
from .models import AssistantConfig, ChatMessage, ToolCall
from .provider import LLMProvider
from .tools import execute_tool
from .memory import save_session, load_session

class AIAssistant:
    """The main autonomous AI Assistant agent."""

    def __init__(self, config: AssistantConfig, session_id: Optional[str] = None):
        self.config = config
        self.session_id = session_id or str(uuid.uuid4())[:8]
        self.title = "New Chat"
        self.messages: List[ChatMessage] = []
        self.provider = LLMProvider(self.config)

        # Load existing session if present
        existing = load_session(self.session_id)
        if existing:
            self.title = existing.get("title", "New Chat")
            raw_msgs = existing.get("messages", [])
            self.messages = [ChatMessage.from_dict(m) for m in raw_msgs]

    def update_config(self, **kwargs):
        """Updates configuration properties dynamically."""
        for k, v in kwargs.items():
            if hasattr(self.config, k):
                setattr(self.config, k, v)
        self.provider = LLMProvider(self.config)

    def new_session(self) -> str:
        """Starts a fresh session and returns the new session ID."""
        self.session_id = str(uuid.uuid4())[:8]
        self.title = "New Chat"
        self.messages = []
        return self.session_id

    def load_session_by_id(self, session_id: str) -> bool:
        """Switches to an existing session by ID."""
        data = load_session(session_id)
        if not data:
            return False
        self.session_id = session_id
        self.title = data.get("title", "Chat Session")
        self.messages = [ChatMessage.from_dict(m) for m in data.get("messages", [])]
        return True

    def ask(self, user_input: str, enable_tools: bool = True) -> Generator[Dict[str, Any], None, None]:
        """Sends user input to the assistant and yields real-time events:
        - {"type": "user_message", "content": ...}
        - {"type": "tool_start", "name": ..., "args": ...}
        - {"type": "tool_end", "name": ..., "result": ...}
        - {"type": "delta", "text": ...}
        - {"type": "done", "full_text": ...}
        - {"type": "error", "error": ...}
        """
        # 1. Record user message
        user_msg = ChatMessage(role="user", content=user_input)
        self.messages.append(user_msg)
        yield {"type": "user_message", "content": user_input}

        max_tool_rounds = 6
        round_count = 0

        while round_count < max_tool_rounds:
            round_count += 1
            tool_calls_to_run: List[ToolCall] = []
            current_assistant_text = ""

            # Stream generation from LLM
            stream_gen = self.provider.stream_generate(self.messages, enable_tools=enable_tools)

            for chunk in stream_gen:
                ctype = chunk.get("type")
                if ctype == "delta":
                    delta_text = chunk.get("text", "")
                    current_assistant_text += delta_text
                    yield {"type": "delta", "text": delta_text}
                elif ctype == "tool_call":
                    tool_calls_to_run.append(chunk["tool_call"])
                elif ctype == "error":
                    yield chunk
                    return

            # If no tool calls were made, we have our final text response!
            if not tool_calls_to_run:
                # Record final assistant response
                self.messages.append(ChatMessage(role="model", content=current_assistant_text))
                save_session(self.session_id, self.title, self.messages)
                yield {"type": "done", "full_text": current_assistant_text}
                return

            # Otherwise, the assistant requested tool executions
            # 1. Record model's tool calls
            model_turn = ChatMessage(
                role="model",
                content=current_assistant_text,
                tool_calls=[{"name": tc.name, "args": tc.args} for tc in tool_calls_to_run]
            )
            self.messages.append(model_turn)

            # 2. Execute each tool and collect results
            executed_results = []
            for tc in tool_calls_to_run:
                yield {"type": "tool_start", "name": tc.name, "args": tc.args}
                tool_output = execute_tool(tc.name, tc.args)
                yield {"type": "tool_end", "name": tc.name, "result": tool_output}
                executed_results.append({
                    "name": tc.name,
                    "result": tool_output
                })

            # 3. Append tool responses as user turn
            tool_response_msg = ChatMessage(
                role="user",
                content="",
                tool_results=executed_results
            )
            self.messages.append(tool_response_msg)

        # Max tool rounds reached fallback
        fallback_msg = "Reached maximum tool execution steps."
        self.messages.append(ChatMessage(role="model", content=fallback_msg))
        save_session(self.session_id, self.title, self.messages)
        yield {"type": "done", "full_text": fallback_msg}
