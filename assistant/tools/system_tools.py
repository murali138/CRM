"""
System information and web query tools for the AI Assistant.
"""
import platform
import datetime
import urllib.request
import re
from typing import Dict, Any

def get_system_info() -> Dict[str, Any]:
    """Returns current date, time, operating system, and machine details."""
    now = datetime.datetime.now()
    return {
        "current_time": now.strftime("%Y-%m-%d %H:%M:%S"),
        "date": now.strftime("%A, %B %d, %Y"),
        "timezone": str(datetime.datetime.now().astimezone().tzinfo),
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "architecture": platform.machine(),
        "python_version": platform.python_version()
    }

def fetch_webpage(url: str, max_chars: int = 4000) -> Dict[str, Any]:
    """Fetches text content from a public web URL and extracts clean readable text."""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="replace")

        # Strip scripts and style elements
        html = re.sub(r"<script.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r"<style.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)

        # Extract title
        title_match = re.search(r"<title>(.*?)</title>", html, flags=re.IGNORECASE)
        title = title_match.group(1).strip() if title_match else url

        # Strip tags and normalize whitespace
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text).strip()

        truncated = len(text) > max_chars
        preview = text[:max_chars]

        return {
            "url": url,
            "title": title,
            "content": preview,
            "truncated": truncated
        }
    except Exception as e:
        return {"error": f"Failed to fetch {url}: {str(e)}"}
