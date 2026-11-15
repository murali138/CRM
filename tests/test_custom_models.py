"""
Unit tests for Custom Models and Ollama Modelfile generation.
"""
import unittest
import os
import shutil
import tempfile
from assistant.custom_models import (
    list_custom_models,
    get_custom_model,
    save_custom_model,
    delete_custom_model
)
from assistant.ollama_builder import generate_modelfile_content

class TestCustomModels(unittest.TestCase):

    def test_default_models_exist(self):
        models = list_custom_models()
        self.assertGreaterEqual(len(models), 2)
        # Check Tamil scholar model exists
        self.assertTrue(any("tamil" in m["id"] for m in models))

    def test_custom_model_crud(self):
        new_model = {
            "id": "test-ai-researcher",
            "name": "AI Researcher",
            "description": "Expert in scientific papers",
            "system_instruction": "Analyze papers thoroughly.",
            "base_provider": "gemini",
            "base_model": "gemini-2.5-pro",
            "voice": "en-US-AriaNeural",
            "temperature": 0.3,
            "icon": "🔬"
        }

        # Save
        saved = save_custom_model(new_model)
        self.assertEqual(saved["id"], "test-ai-researcher")

        # Retrieve
        fetched = get_custom_model("test-ai-researcher")
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["name"], "AI Researcher")

        # Delete
        del_result = delete_custom_model("test-ai-researcher")
        self.assertTrue(del_result)
        self.assertIsNone(get_custom_model("test-ai-researcher"))

    def test_ollama_modelfile_generation(self):
        content = generate_modelfile_content(
            base_model="llama3",
            system_instruction="You are a helpful Tamil poet.",
            temperature=0.8
        )
        self.assertIn("FROM llama3", content)
        self.assertIn("PARAMETER temperature 0.8", content)
        self.assertIn("You are a helpful Tamil poet.", content)

if __name__ == "__main__":
    unittest.main()
