"""
LLM Provider integration supporting Google Gemini REST API, Ollama, and OpenAI.
Pure Python HTTP requests with no native binary/DLL dependencies.
"""
import json
import urllib.request
import urllib.error
from typing import Dict, Any, List, Generator, Tuple, Optional
from .models import AssistantConfig, ChatMessage, ToolCall
from .tools import GEMINI_TOOL_DECLARATIONS

class LLMProvider:
    """Handles communication with LLM backends."""

    def __init__(self, config: AssistantConfig):
        self.config = config

    def _get_gemini_model_name(self) -> str:
        raw = (self.config.model or "gemini-2.5-flash").strip()
        if raw.startswith("models/"):
            raw = raw[7:]
        # If it is 'ollama' or not a recognized gemini/gemma model, default to gemini-2.5-flash
        if raw.lower() == "ollama" or (not raw.startswith("gemini-") and not raw.startswith("gemma-")):
            return "gemini-2.5-flash"
        return raw

    def generate(
        self,
        messages: List[ChatMessage],
        enable_tools: bool = True
    ) -> Tuple[str, List[ToolCall]]:
        """Non-streaming generation returning (text_content, list_of_tool_calls)."""
        if self.config.provider == "ollama" or (self.config.model and self.config.model.lower() == "ollama"):
            return self._generate_ollama(messages)
        elif self.config.provider == "gemini":
            return self._generate_gemini(messages, enable_tools=enable_tools)
        elif self.config.provider == "openai":
            return self._generate_openai(messages)
        else:
            return self._generate_gemini(messages, enable_tools=enable_tools)

    def stream_generate(
        self,
        messages: List[ChatMessage],
        enable_tools: bool = True
    ) -> Generator[Dict[str, Any], None, None]:
        """Streaming generation yielding chunks."""
        if self.config.provider == "ollama" or (self.config.model and self.config.model.lower() == "ollama"):
            yield from self._stream_ollama(messages)
        elif self.config.provider == "gemini":
            yield from self._stream_gemini(messages, enable_tools=enable_tools)
        elif self.config.provider == "openai":
            try:
                text, tool_calls = self._generate_openai(messages)
                for tc in tool_calls:
                    yield {"type": "tool_call", "tool_call": tc}
                if text:
                    yield {"type": "delta", "text": text}
                yield {"type": "done", "text": text}
            except Exception as e:
                yield {"type": "error", "error": str(e)}
        else:
            yield from self._stream_gemini(messages, enable_tools=enable_tools)

    # ==================== GEMINI REST API ====================

    def _build_gemini_payload(self, messages: List[ChatMessage], enable_tools: bool = True) -> Dict[str, Any]:
        contents = []
        for msg in messages:
            role = "model" if msg.role in ("model", "assistant") else "user"
            parts = []

            # Add text content if present
            if msg.content:
                parts.append({"text": msg.content})

            # Add function calls made by model
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    parts.append({
                        "functionCall": {
                            "name": tc["name"],
                            "args": tc.get("args", {})
                        }
                    })

            # Add function responses returned from tool executions
            if msg.tool_results:
                for tr in msg.tool_results:
                    parts.append({
                        "functionResponse": {
                            "name": tr["name"],
                            "response": {"output": tr.get("result")}
                        }
                    })

            if parts:
                contents.append({"role": role, "parts": parts})

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": self.config.temperature,
            }
        }

        if self.config.system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": self.config.system_instruction}]
            }

        if enable_tools and GEMINI_TOOL_DECLARATIONS:
            payload["tools"] = [{
                "functionDeclarations": GEMINI_TOOL_DECLARATIONS
            }]

        return payload

    def _generate_gemini(self, messages: List[ChatMessage], enable_tools: bool = True) -> Tuple[str, List[ToolCall]]:
        if not self.config.api_key:
            raise ValueError("Gemini API key is required. Please set GEMINI_API_KEY in your settings or .env file.")

        model_name = self._get_gemini_model_name()
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            f"?key={self.config.api_key}"
        )
        payload = self._build_gemini_payload(messages, enable_tools=enable_tools)
        data_bytes = json.dumps(payload).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=data_bytes,
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                result_json = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404 and model_name != "gemini-2.5-flash":
                self.config.model = "gemini-2.5-flash"
                return self._generate_gemini(messages, enable_tools=enable_tools)
            err_body = e.read().decode("utf-8", errors="replace")
            try:
                parsed_err = json.loads(err_body)
                msg = parsed_err.get("error", {}).get("message", err_body)
            except Exception:
                msg = err_body
            raise RuntimeError(f"Gemini API error ({e.code}): {msg}")
        except Exception as e:
            raise RuntimeError(f"Network error communicating with Gemini: {str(e)}")

        candidates = result_json.get("candidates", [])
        if not candidates:
            return "", []

        content_obj = candidates[0].get("content", {})
        parts = content_obj.get("parts", [])

        full_text = ""
        tool_calls: List[ToolCall] = []

        for part in parts:
            if "text" in part:
                full_text += part["text"]
            if "functionCall" in part:
                fc = part["functionCall"]
                tool_calls.append(ToolCall(name=fc.get("name", ""), args=fc.get("args", {})))

        return full_text, tool_calls

    def _stream_gemini(
        self,
        messages: List[ChatMessage],
        enable_tools: bool = True
    ) -> Generator[Dict[str, Any], None, None]:
        if not self.config.api_key:
            yield {
                "type": "error",
                "error": "Gemini API key is required. Please enter your API key in the settings sidebar or set GEMINI_API_KEY in .env."
            }
            return

        model_name = self._get_gemini_model_name()
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:streamGenerateContent"
            f"?key={self.config.api_key}&alt=sse"
        )
        payload = self._build_gemini_payload(messages, enable_tools=enable_tools)
        data_bytes = json.dumps(payload).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=data_bytes,
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        accumulated_text = ""
        tool_calls_yielded = False

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                buffer = ""
                for line in resp:
                    decoded = line.decode("utf-8", errors="replace")
                    if decoded.startswith("data: "):
                        data_str = decoded[6:].strip()
                        if not data_str:
                            continue
                        try:
                            chunk = json.loads(data_str)
                            candidates = chunk.get("candidates", [])
                            if candidates:
                                parts = candidates[0].get("content", {}).get("parts", [])
                                for part in parts:
                                    if "text" in part:
                                        text_piece = part["text"]
                                        accumulated_text += text_piece
                                        yield {"type": "delta", "text": text_piece}
                                    if "functionCall" in part:
                                        fc = part["functionCall"]
                                        yield {
                                            "type": "tool_call",
                                            "tool_call": ToolCall(
                                                name=fc.get("name", ""),
                                                args=fc.get("args", {})
                                            )
                                        }
                                        tool_calls_yielded = True
                        except json.JSONDecodeError:
                            continue

            yield {"type": "done", "text": accumulated_text}

        except urllib.error.HTTPError as e:
            if e.code == 404:
                # Automatic recovery: fallback to gemini-2.5-flash
                if model_name != "gemini-2.5-flash":
                    self.config.model = "gemini-2.5-flash"
                    yield {
                        "type": "delta",
                        "text": f"*[Model '{model_name}' was not found (404). Automatically switched to 'gemini-2.5-flash']* \n\n"
                    }
                    yield from self._stream_gemini(messages, enable_tools=enable_tools)
                    return
                else:
                    yield {
                        "type": "error",
                        "error": f"Gemini API 404 Error: Model '{model_name}' was not found on Google's API. Please verify your Gemini API key has access to Gemini 2.5 models at https://aistudio.google.com/app/apikey"
                    }
                    return

            err_body = e.read().decode("utf-8", errors="replace")
            try:
                parsed_err = json.loads(err_body)
                msg = parsed_err.get("error", {}).get("message", err_body)
            except Exception:
                msg = err_body
            yield {"type": "error", "error": f"Gemini API error ({e.code}): {msg}"}
        except Exception as e:
            yield {"type": "error", "error": f"Network error: {str(e)}"}

    # ==================== OLLAMA LOCAL API ====================

    def _generate_ollama(self, messages: List[ChatMessage]) -> Tuple[str, List[ToolCall]]:
        url = "http://localhost:11434/api/chat"
        formatted_messages = []
        if self.config.system_instruction:
            formatted_messages.append({"role": "system", "content": self.config.system_instruction})

        for m in messages:
            formatted_messages.append({"role": m.role, "content": m.content})

        data_bytes = json.dumps({
            "model": self.config.model or "llama3",
            "messages": formatted_messages,
            "stream": False
        }).encode("utf-8")

        req = urllib.request.Request(url, data=data_bytes, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            return res.get("message", {}).get("content", ""), []
        except Exception as e:
            raise RuntimeError(f"Ollama connection error. Is Ollama running on http://localhost:11434? Error: {e}")

    def _stream_ollama(self, messages: List[ChatMessage]) -> Generator[Dict[str, Any], None, None]:
        url = "http://localhost:11434/api/chat"
        formatted_messages = []
        if self.config.system_instruction:
            formatted_messages.append({"role": "system", "content": self.config.system_instruction})

        for m in messages:
            formatted_messages.append({"role": m.role, "content": m.content})

        data_bytes = json.dumps({
            "model": self.config.model or "llama3",
            "messages": formatted_messages,
            "stream": True
        }).encode("utf-8")

        req = urllib.request.Request(url, data=data_bytes, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                full_text = ""
                for line in resp:
                    chunk = json.loads(line.decode("utf-8"))
                    delta = chunk.get("message", {}).get("content", "")
                    if delta:
                        full_text += delta
                        yield {"type": "delta", "text": delta}
                yield {"type": "done", "text": full_text}
        except Exception as e:
            yield {"type": "error", "error": f"Ollama error: {e}"}

    # ==================== OPENAI COMPATIBLE API ====================

    def _generate_openai(self, messages: List[ChatMessage]) -> Tuple[str, List[ToolCall]]:
        if not self.config.api_key:
            raise ValueError("OpenAI API key is required.")

        url = "https://api.openai.com/v1/chat/completions"
        formatted_messages = []
        if self.config.system_instruction:
            formatted_messages.append({"role": "system", "content": self.config.system_instruction})

        for m in messages:
            formatted_messages.append({"role": m.role, "content": m.content})

        data_bytes = json.dumps({
            "model": self.config.model or "gpt-4o",
            "messages": formatted_messages,
            "temperature": self.config.temperature
        }).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=data_bytes,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.config.api_key}"
            }
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            content = res["choices"][0]["message"]["content"]
            return content, []
        except Exception as e:
            raise RuntimeError(f"OpenAI API error: {e}")
