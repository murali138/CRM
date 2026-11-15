"""
Ollama Modelfile generator and builder.
Allows packaging custom local models with specialized system instructions.
"""
import os
import subprocess
from typing import Dict, Any
from .custom_models import save_custom_model

MODELFILES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "modelfiles"))

def generate_modelfile_content(base_model: str, system_instruction: str, temperature: float = 0.7) -> str:
    """Generates standard Ollama Modelfile syntax."""
    lines = [
        f"FROM {base_model}",
        f"PARAMETER temperature {temperature}",
    ]
    if system_instruction:
        # Quote system prompt
        escaped = system_instruction.replace('"""', '\\"\\"\\"')
        lines.append(f'SYSTEM """\n{escaped}\n"""')
    return "\n".join(lines) + "\n"

def build_ollama_model(
    model_name: str,
    base_model: str = "llama3",
    system_instruction: str = "",
    temperature: float = 0.7,
    voice: str = "ta-IN-PallaviNeural",
    icon: str = "🦙"
) -> Dict[str, Any]:
    """Generates a Modelfile and runs `ollama create <model_name>`."""
    os.makedirs(MODELFILES_DIR, exist_ok=True)
    # Sanitize name
    clean_name = "".join(c if c.isalnum() or c in ("-", "_") else "-" for c in model_name.lower())
    modelfile_path = os.path.join(MODELFILES_DIR, f"{clean_name}.Modelfile")

    content = generate_modelfile_content(base_model, system_instruction, temperature)
    with open(modelfile_path, "w", encoding="utf-8") as f:
        f.write(content)

    # Check if ollama CLI is present
    try:
        proc = subprocess.run(
            ["ollama", "create", clean_name, "-f", modelfile_path],
            capture_output=True,
            text=True,
            timeout=120
        )
        if proc.returncode == 0:
            success = True
            msg = f"Ollama model '{clean_name}' created successfully!"
        else:
            success = False
            msg = f"Ollama error: {proc.stderr or proc.stdout}"
    except FileNotFoundError:
        # Ollama CLI not installed/in PATH, save Modelfile anyway
        success = False
        msg = f"Modelfile saved at '{modelfile_path}'. Ollama CLI is not found on PATH. Run 'ollama create {clean_name} -f {modelfile_path}' once Ollama is installed."
    except Exception as e:
        success = False
        msg = f"Build failed: {str(e)}"

    # Save to custom models registry
    profile = {
        "id": clean_name,
        "name": model_name,
        "description": f"Custom Ollama model based on {base_model}",
        "system_instruction": system_instruction,
        "base_provider": "ollama",
        "base_model": clean_name,
        "voice": voice,
        "temperature": temperature,
        "icon": icon,
        "enable_tools": True,
        "modelfile_path": modelfile_path
    }
    save_custom_model(profile)

    return {
        "success": success,
        "message": msg,
        "model": profile,
        "modelfile_path": modelfile_path
    }
