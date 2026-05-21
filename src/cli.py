#!/usr/bin/env python3
"""CLI chat interface for the retail data analysis agent."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

import platform
import subprocess

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text

from src.agent.runner import AgentRunner
from src.llm import (
    QuotaExceededError,
    format_api_error,
    is_provider_blocked_error,
    is_quota_error,
)
from src.observability.langsmith_setup import configure_langsmith, langsmith_enabled
from src.settings import (
    LANGSMITH_PROJECT,
    MANAGER_ID,
    MEMORY_CHECKPOINTER,
    MEMORY_LONG_TERM_MODE,
)

if not configure_langsmith():
    load_dotenv(ROOT / ".env", override=True)
    configure_langsmith()

console = Console()


def _print_chart(path: str | None) -> None:
    if not path:
        return
    p = Path(path)
    if not p.exists():
        return
    console.print(Text("\nChart:", style="bold green"))
    console.print(f"  {p.resolve()}")
    if platform.system() == "Darwin":
        subprocess.run(["open", str(p.resolve())], check=False)


def print_banner(runner: AgentRunner) -> None:
    console.print(
        Panel(
            "[bold]Retail Data Analysis Agent[/bold]\n"
            "Dataset: bigquery-public-data.thelook_ecommerce\n"
            f"Manager: {MANAGER_ID}\n"
            f"Thread: {runner.thread_id} (short-term memory)\n"
            f"Memory: session={MEMORY_CHECKPOINTER} long_term={MEMORY_LONG_TERM_MODE}\n"
            f"LangSmith: {'on → ' + LANGSMITH_PROJECT if langsmith_enabled() else 'off (set LANGSMITH_TRACING=true)'}\n\n"
            "Commands:\n"
            "  /schema — database structure\n"
            "  /new    — start a new conversation thread\n"
            "  /thread — show current thread id\n"
            "  /history — previous Q&A in this thread\n"
            "  /quit   — exit\n\n"
            "Long-term memory: say [italic]I prefer charts[/italic] or [italic]I prefer tables[/italic].\n"
            "Answers: findings + table + chart (when data is plottable).\n\n"
            f"Engine: {runner.engine_label}\n"
            "Planner → advisory OR Deep Agent ReAct (tools + BigQuery).",
            title="Retail Deep Agent",
        )
    )


def main() -> None:
    try:
        runner = AgentRunner()
    except Exception as e:
        console.print(f"[red]Failed to start agent:[/red] {e}")
        console.print("Check GEMINI_API_KEY in .env and GCP auth for BigQuery.")
        sys.exit(1)

    print_banner(runner)

    while True:
        try:
            user_input = console.input("\n[bold cyan]You:[/bold cyan] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nGoodbye.")
            break

        if not user_input:
            continue
        if user_input.lower() in ("/quit", "/exit", "quit", "exit"):
            console.print("Goodbye.")
            break
        if user_input.lower() == "/new":
            tid = runner.new_thread()
            console.print(f"[green]New conversation thread:[/green] {tid}")
            continue
        if user_input.lower() == "/thread":
            console.print(f"Thread id: {runner.thread_id}")
            continue
        if user_input.lower() == "/history":
            user_input = "What was my previous question and answer in this thread?"
            continue
        if user_input.lower() == "/schema":
            user_input = "What tables are in the ecommerce dataset and how do they relate?"

        console.print("[dim]Thinking...[/dim]")
        try:
            detail = runner.run_detailed(user_input)
            response = detail["answer"]
            console.print("\n[bold green]Agent:[/bold green]")
            console.print(Markdown(response))
            _print_chart(detail.get("chart_path") or runner.last_chart_path)
        except QuotaExceededError as e:
            console.print(f"[yellow]{e}[/yellow]")
        except Exception as e:
            err = format_api_error(e)
            if is_quota_error(str(e)) or is_provider_blocked_error(str(e)):
                console.print(f"[yellow]{err}[/yellow]")
            else:
                console.print(
                    f"[red]Something went wrong, but the session is still active.[/red]\n{err}"
                )


if __name__ == "__main__":
    main()
