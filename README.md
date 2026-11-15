# 🤖 Personal AI Assistant

A fast, intelligent, and customizable personal AI assistant with both a modern **Web UI** and an interactive **Terminal CLI**. Equipped with autonomous tools for workspace file management, Python calculations, persistent notes, and system inspection.

---

## ✨ Key Features

- 🌐 **Modern Web UI**: Sleek glassmorphic dark interface with real-time streaming (SSE), session switcher, and responsive controls.
- 💻 **Rich Terminal CLI**: Interactive CLI with syntax highlighting, markdown rendering, and command shortcuts (`/notes`, `/sessions`, `/model`).
- ⚡ **Autonomous Tool Execution**:
  - 📁 **File Tools**: Explore directories, read files, search project contents, and write files.
  - 🐍 **Python Runner**: Execute Python expressions and scripts on the fly for calculations or data processing.
  - 📝 **Persistent Memory & Notes**: Save, search, and manage persistent notes across sessions.
  - 🔍 **System & Web Fetch**: Get local date/time, machine specifications, and fetch readable webpage content.
- 🎙️ **Voice Integration**: Built-in speech-to-text input and natural Tamil neural voice playback (`ta-IN-PallaviNeural`, `ta-IN-ValluvarNeural`).
- ✨ **Custom Model Studio**: Create, edit, and run your own custom models and agent personas with custom system prompts, temperature, dedicated voice, and Ollama `Modelfile` generator.
- 🧠 **Multi-Model Support**: Powered by Google Gemini (`gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-3.7-flash`), local models via **Ollama**, or OpenAI endpoints.
- 🔒 **Zero Native Binary Bottlenecks**: Pure-Python REST implementation designed to run smoothly on any Windows environment.

---

## 🚀 Quick Start

### 1. Configure Your API Key

You can get a free API key at [Google AI Studio](https://aistudio.google.com/app/apikey).

Set it in `.env` (or enter it directly via the in-app Web UI settings):
```env
GEMINI_API_KEY="your_api_key_here"
```

### 2. Launch the Assistant

#### Option A: Launch the Web UI (Default)
```powershell
python app.py
```
This automatically starts the local server and opens `http://localhost:8000` in your browser.

#### Option B: Launch the Terminal CLI
```powershell
python app.py --cli
```

---

## 🛠️ Project Structure

```
e:\New folder\
├── app.py                      # Main application entry point (Web / CLI)
├── cli.py                      # Rich terminal interactive client
├── requirements.txt            # Python dependencies
├── .env.example                # API key & configuration template
├── assistant/
│   ├── __init__.py
│   ├── core.py                 # Autonomous agent loop & execution controller
│   ├── models.py               # Data models (ChatMessage, ToolCall, Config)
│   ├── provider.py             # Multi-model LLM provider (Gemini, Ollama, OpenAI)
│   ├── memory.py               # Session saving/loading/persistence
│   └── tools/                  # Autonomous toolset
│       ├── __init__.py         # Tool registry & schemas
│       ├── file_tools.py       # File reading, writing, searching
│       ├── code_runner.py      # Python execution sandbox
│       ├── notes_tools.py      # Persistent note memory
│       └── system_tools.py     # System specs, time, and web query
└── web/
    ├── server.py               # Multithreaded SSE HTTP server
    └── static/
        └── index.html          # Modern glassmorphic Web UI
```

---

## 💡 Example Prompts to Try

- *"List all the files in this workspace and tell me what the project does."*
- *"Calculate 2 to the power of 32 minus 1 using Python."*
- *"Remember to finish the documentation and save a note titled 'Docs Todo'."*
- *"Show me all my saved notes."*
- *"What is today's date, time, and operating system?"*
