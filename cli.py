"""
Rich interactive CLI mode for the AI Assistant.
"""
import os
import sys

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt
from rich.table import Table

from assistant.models import AssistantConfig
from assistant.core import AIAssistant
from assistant.memory import list_sessions
from assistant.tools.notes_tools import list_notes
from web.server import load_env_key

console = Console()

def print_banner():
    banner_text = (
        "[bold cyan]🤖 Personal AI Assistant[/bold cyan]\n"
        "[dim]Powered by Google Gemini • Equipped with Local Tools[/dim]\n\n"
        "Type your prompt or use commands:\n"
        "  [yellow]/help[/yellow]     Show command menu\n"
        "  [yellow]/new[/yellow]      Start a new conversation\n"
        "  [yellow]/notes[/yellow]    View saved notes\n"
        "  [yellow]/sessions[/yellow] View previous chat sessions\n"
        "  [yellow]/exit[/yellow]     Exit assistant"
    )
    console.print(Panel(banner_text, border_style="bright_blue", expand=False))

def run_cli():
    api_key = load_env_key()
    if not api_key:
        console.print("[yellow]⚠️ No GEMINI_API_KEY found in .env or environment.[/yellow]")
        entered_key = Prompt.ask("[cyan]Enter your Gemini API key (or press Enter to skip if using Ollama)[/cyan]", default="")
        if entered_key:
            api_key = entered_key
            from web.server import save_env_key
            save_env_key(api_key)
            console.print("[green]✓ Key saved to .env file.[/green]")

    config = AssistantConfig(api_key=api_key)
    assistant = AIAssistant(config)

    print_banner()

    while True:
        try:
            user_input = Prompt.ask("\n[bold green]You[/bold green]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Goodbye![/dim]")
            break

        if not user_input:
            continue

        # Command handling
        if user_input.lower() in ("/exit", "/quit", "exit", "quit"):
            console.print("[dim]Goodbye![/dim]")
            break

        if user_input.lower() == "/help":
            table = Table(title="Available Commands", border_style="dim")
            table.add_column("Command", style="cyan")
            table.add_column("Description")
            table.add_row("/new", "Start a brand new chat session")
            table.add_row("/sessions", "List previous chat sessions")
            table.add_row("/notes", "List notes saved in memory")
            table.add_row("/model", "Switch model (e.g. gemini-2.5-flash, gemini-2.5-pro)")
            table.add_row("/exit", "Exit CLI")
            console.print(table)
            continue

        if user_input.lower() == "/new":
            sess_id = assistant.new_session()
            console.print(f"[green]✓ Started new conversation session: {sess_id}[/green]")
            continue

        if user_input.lower() == "/notes":
            notes_data = list_notes()
            notes = notes_data.get("notes", [])
            if not notes:
                console.print("[yellow]No notes saved yet.[/yellow]")
            else:
                table = Table(title="Saved Notes", border_style="magenta")
                table.add_column("ID", style="dim")
                table.add_column("Title", style="bold")
                table.add_column("Content")
                table.add_column("Date", style="dim")
                for n in notes:
                    table.add_row(n["id"], n["title"], n["content"][:60], n["created_at"])
                console.print(table)
            continue

        if user_input.lower() == "/sessions":
            sessions = list_sessions()
            if not sessions:
                console.print("[yellow]No saved sessions found.[/yellow]")
            else:
                table = Table(title="Chat Sessions", border_style="blue")
                table.add_column("ID", style="cyan")
                table.add_column("Title", style="bold")
                table.add_column("Messages", style="dim")
                for s in sessions:
                    active = " [green](current)[/green]" if s["id"] == assistant.session_id else ""
                    table.add_row(s["id"], s["title"] + active, str(s["message_count"]))
                console.print(table)
            continue

        if user_input.lower().startswith("/model"):
            parts = user_input.split()
            if len(parts) > 1:
                new_model = parts[1]
                assistant.update_config(model=new_model)
                console.print(f"[green]✓ Switched model to: {new_model}[/green]")
            else:
                console.print(f"[cyan]Current model: {assistant.config.model}[/cyan]")
                console.print("[dim]Usage: /model <model_name>[/dim]")
            continue

        # Normal message flow
        console.print(f"\n[bold blue]Assistant[/bold blue]:", end=" ")
        with console.status("[dim]Thinking & checking tools...[/dim]", spinner="dots") as status:
            response_generator = assistant.ask(user_input)
            active_status = True

            accumulated_response = ""
            for event in response_generator:
                etype = event.get("type")
                if etype == "tool_start":
                    if active_status:
                        status.stop()
                        active_status = False
                    console.print(f"\n[bold yellow]⚡ Executing tool:[/bold yellow] [cyan]{event['name']}[/cyan] with args: [dim]{event['args']}[/dim]")
                elif etype == "tool_end":
                    res_preview = str(event.get("result", ""))[:120]
                    console.print(f"[dim green]✓ Result:[/dim green] [dim]{res_preview}...[/dim]")
                elif etype == "delta":
                    if active_status:
                        status.stop()
                        active_status = False
                    accumulated_response += event.get("text", "")
                    sys.stdout.write(event.get("text", ""))
                    sys.stdout.flush()
                elif etype == "error":
                    if active_status:
                        status.stop()
                        active_status = False
                    console.print(f"\n[bold red]⚠️ Error:[/bold red] {event.get('error')}")

            if active_status:
                status.stop()

        sys.stdout.write("\n")

if __name__ == "__main__":
    run_cli()
