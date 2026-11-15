"""
High-quality Neural Text-to-Speech (TTS) engine using Microsoft Edge Neural voices.
Supports natural Tamil voices (ta-IN-PallaviNeural, ta-IN-ValluvarNeural) and multi-lingual output.
"""
import re
import io
import asyncio
from typing import Optional, List, Dict

try:
    import edge_tts
    EDGE_TTS_AVAILABLE = True
except ImportError:
    EDGE_TTS_AVAILABLE = False

AVAILABLE_VOICES: List[Dict[str, str]] = [
    {
        "id": "ta-IN-PallaviNeural",
        "name": "Pallavi (பல்லவி - Indian Tamil Female)",
        "language": "ta-IN",
        "gender": "Female"
    },
    {
        "id": "ta-IN-ValluvarNeural",
        "name": "Valluvar (வள்ளுவர் - Indian Tamil Male)",
        "language": "ta-IN",
        "gender": "Male"
    },
    {
        "id": "ta-LK-SaranyaNeural",
        "name": "Saranya (சரண்யா - Sri Lankan Tamil Female)",
        "language": "ta-LK",
        "gender": "Female"
    },
    {
        "id": "ta-LK-KumarNeural",
        "name": "Kumar (குமார் - Sri Lankan Tamil Male)",
        "language": "ta-LK",
        "gender": "Male"
    },
    {
        "id": "en-IN-NeerjaNeural",
        "name": "Neerja (Indian English Female)",
        "language": "en-IN",
        "gender": "Female"
    },
    {
        "id": "en-IN-PrabhatNeural",
        "name": "Prabhat (Indian English Male)",
        "language": "en-IN",
        "gender": "Male"
    },
    {
        "id": "en-US-AriaNeural",
        "name": "Aria (US English Female)",
        "language": "en-US",
        "gender": "Female"
    }
]

def contains_tamil(text: str) -> bool:
    """Checks if text contains Tamil Unicode characters (\u0B80-\u0BFF)."""
    return bool(re.search(r"[\u0B80-\u0BFF]", text))

def clean_text_for_speech(text: str) -> str:
    """Removes code blocks, markdown symbols, and URLs for fluid natural speech."""
    # Remove code blocks ```...```
    cleaned = re.sub(r"```[\s\S]*?```", " [குறியீடு பகுதி] ", text)
    # Remove inline code `...`
    cleaned = re.sub(r"`[^`]*`", "", cleaned)
    # Remove URLs
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    # Remove markdown headers and emphasis
    cleaned = re.sub(r"[#*_~>]+", " ", cleaned)
    # Remove HTML tags
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    # Remove multiple spaces and newlines
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned

async def generate_speech_bytes_async(text: str, voice: Optional[str] = None) -> bytes:
    """Generates MP3 audio bytes using edge_tts for natural-sounding speech."""
    if not EDGE_TTS_AVAILABLE:
        raise RuntimeError("edge-tts is not installed.")

    clean = clean_text_for_speech(text)
    if not clean:
        clean = " "

    # Auto-detect language if voice not explicitly provided
    if not voice:
        if contains_tamil(clean):
            voice = "ta-IN-PallaviNeural"
        else:
            voice = "en-IN-NeerjaNeural"

    communicate = edge_tts.Communicate(clean, voice)
    audio_stream = io.BytesIO()

    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_stream.write(chunk["data"])

    return audio_stream.getvalue()

def generate_speech_bytes(text: str, voice: Optional[str] = None) -> bytes:
    """Synchronous wrapper for generating speech bytes."""
    return asyncio.run(generate_speech_bytes_async(text, voice))
