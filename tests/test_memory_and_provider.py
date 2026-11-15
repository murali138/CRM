"""
Tests for session memory and LLM provider payloads.
"""
import unittest
import os
import shutil
import tempfile
from assistant.models import AssistantConfig, ChatMessage, ToolCall
from assistant.memory import save_session, load_session, list_sessions, delete_session
from assistant.provider import LLMProvider

class TestMemoryAndProvider(unittest.TestCase):

    def test_session_lifecycle(self):
        test_session_id = "test_sess_123"
        messages = [
            ChatMessage(role="user", content="Hello assistant"),
            ChatMessage(role="model", content="Hello! How can I help you today?")
        ]

        # Save session
        save_session(test_session_id, "Test Greeting", messages)

        # Load session
        loaded = load_session(test_session_id)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["title"], "Test Greeting")
        self.assertEqual(len(loaded["messages"]), 2)
        self.assertEqual(loaded["messages"][0]["content"], "Hello assistant")

        # List sessions
        sessions = list_sessions()
        self.assertTrue(any(s["id"] == test_session_id for s in sessions))

        # Delete session
        deleted = delete_session(test_session_id)
        self.assertTrue(deleted)
        self.assertIsNone(load_session(test_session_id))

    def test_gemini_payload_builder(self):
        config = AssistantConfig(
            provider="gemini",
            model="gemini-2.5-flash",
            api_key="dummy_key",
            system_instruction="You are a helpful assistant."
        )
        provider = LLMProvider(config)
        messages = [
            ChatMessage(role="user", content="What files are in the folder?"),
            ChatMessage(
                role="model",
                content="",
                tool_calls=[{"name": "list_files", "args": {"path": "."}}]
            ),
            ChatMessage(
                role="user",
                content="",
                tool_results=[{"name": "list_files", "result": {"entries": []}}]
            )
        ]

        payload = provider._build_gemini_payload(messages, enable_tools=True)
        self.assertIn("contents", payload)
        self.assertIn("systemInstruction", payload)
        self.assertIn("tools", payload)
        self.assertEqual(len(payload["contents"]), 3)

        # Verify functionCall and functionResponse format
        self.assertIn("functionCall", payload["contents"][1]["parts"][0])
        self.assertIn("functionResponse", payload["contents"][2]["parts"][0])

if __name__ == "__main__":
    unittest.main()
