"""
Unit tests for Tamil Neural Text-to-Speech (TTS) integration.
"""
import unittest
from assistant.tts import (
    contains_tamil,
    clean_text_for_speech,
    AVAILABLE_VOICES,
    generate_speech_bytes
)

class TestTTSIntegration(unittest.TestCase):

    def test_tamil_detection(self):
        self.assertTrue(contains_tamil("வணக்கம் உலகம்"))
        self.assertTrue(contains_tamil("Hello வணக்கம்!"))
        self.assertFalse(contains_tamil("Hello world! 123"))

    def test_text_cleaning(self):
        raw = "Here is code: ```python\nprint('hi')\n``` and url https://example.com and **bold text**."
        cleaned = clean_text_for_speech(raw)
        self.assertNotIn("```", cleaned)
        self.assertNotIn("https://", cleaned)
        self.assertNotIn("**", cleaned)
        self.assertIn("bold text", cleaned)

    def test_voices_list(self):
        self.assertGreater(len(AVAILABLE_VOICES), 3)
        tamil_voices = [v for v in AVAILABLE_VOICES if "ta-" in v["language"]]
        self.assertTrue(any(v["id"] == "ta-IN-PallaviNeural" for v in tamil_voices))
        self.assertTrue(any(v["id"] == "ta-IN-ValluvarNeural" for v in tamil_voices))

    def test_generate_tamil_speech(self):
        # Generate a small sample audio
        text = "வணக்கம்"
        audio = generate_speech_bytes(text, voice="ta-IN-PallaviNeural")
        self.assertIsInstance(audio, bytes)
        self.assertGreater(len(audio), 500)

if __name__ == "__main__":
    unittest.main()
