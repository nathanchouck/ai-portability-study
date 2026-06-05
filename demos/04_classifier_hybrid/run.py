"""
Demo 4 — SAL Classifier, Hybrid (structural + LLM)

Claim: Adding one LLM pass resolves the `unresolved` spans Demo 3's structural classifier
left behind — the prose that structure alone can't place — turning a partial classification
into a complete one.

It runs the EXACT same structural pass as Demo 3 (shared demos/classifier.py), then sends
only the leftover `unresolved` spans to Anthropic (claude-haiku-4-5-20251001) in a single
batched call for a final label.

    python demos/04_classifier_hybrid/run.py                 # first skill found
    python demos/04_classifier_hybrid/run.py raffle-winner-picker
    python demos/04_classifier_hybrid/run.py skills/d3js

Requires ANTHROPIC_API_KEY.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

# Make the shared classifier importable (it sits in demos/, one level up).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from classifier import (  # noqa: E402
    CLASS_STYLE,
    LLM_MODEL,
    REPO_ROOT,
    available_skills,
    classify_skill,
    llm_resolve,
    resolve_skill,
    short,
)

# Windows terminals/pipes can default to a legacy codepage (cp1252); force UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

load_dotenv()
console = Console()

MODEL = LLM_MODEL
MAX_ROWS = 80

# Haiku 4.5 pricing (USD per token): $1.00 / 1M input, $5.00 / 1M output.
PRICE_IN = 1.00 / 1_000_000
PRICE_OUT = 5.00 / 1_000_000


def main():
    if not os.getenv("ANTHROPIC_API_KEY"):
        console.print("[red]ANTHROPIC_API_KEY is not set — Demo 4 needs it for the LLM pass.[/red]")
        console.print("[dim]Copy .env.example to .env and add your key, or run Demo 3 (offline).[/dim]")
        sys.exit(1)

    arg = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        skill_path = resolve_skill(arg)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)

    # --- Structural pass (identical to Demo 3) ---
    meta, spans = classify_skill(skill_path)
    unresolved = [s for s in spans if s["label"] == "unresolved"]

    try:
        rel = skill_path.relative_to(REPO_ROOT)
    except ValueError:
        rel = skill_path
    names = ", ".join(p.parent.name for p in available_skills())

    console.print()
    console.rule("[bold white]Hybrid SAL classifier (structural + LLM)", style="white")
    console.print(f"  [bold]Skill:[/bold] {meta.get('name', skill_path.parent.name)}")
    console.print(f"  [bold]File:[/bold]  {rel}")
    console.print(f"  [dim]Available skills: {names}  ·  pass one as an argument[/dim]")
    console.print(
        f"  Structural pass placed [green]{len(spans) - len(unresolved)}[/green] of"
        f" [bold]{len(spans)}[/bold] spans; [magenta]{len(unresolved)}[/magenta] left"
        " unresolved.\n"
    )

    # --- LLM pass over the unresolved spans ---
    in_tok = out_tok = 0
    if unresolved:
        console.print(f"  [dim]Sending {len(unresolved)} unresolved spans to {MODEL} …[/dim]")
        try:
            in_tok, out_tok = llm_resolve(unresolved)
        except Exception as exc:
            console.print(f"[red]  LLM pass failed: {exc}[/red]")
            sys.exit(1)
        console.print()
    else:
        console.print("  [green]Nothing left for the LLM — structure placed every span.[/green]\n")

    # --- Table ---
    table = Table(show_lines=False, header_style="bold white")
    table.add_column("#", justify="right", style="dim", width=3)
    table.add_column("Span", overflow="fold")
    table.add_column("Final class", width=18)
    table.add_column("Resolved by", width=11)
    table.add_column("Detail", style="dim", overflow="fold")

    for idx, s in enumerate(spans[:MAX_ROWS], 1):
        style = CLASS_STYLE.get(s["label"], "white")
        if s["resolved_by"] == "llm":
            by = "[bold yellow]llm ▲[/bold yellow]"
        else:
            by = "[dim]structural[/dim]"
        table.add_row(
            str(idx),
            short(s["text"]),
            f"[{style}]{s['label']}[/{style}]",
            by,
            s["rule"],
        )
    console.print(table)
    if len(spans) > MAX_ROWS:
        console.print(f"[dim]  … {len(spans) - MAX_ROWS} more spans not shown (counted in summary).[/dim]")

    # --- Summary ---
    total = len(spans)
    structural = total - len(unresolved)
    rescued = sum(1 for s in unresolved if s["label"] != "ambiguous")
    still_ambiguous = len(unresolved) - rescued

    console.print()
    console.rule("[bold white]Summary", style="white")
    grid = Table.grid(padding=(0, 2))
    grid.add_column(justify="right")
    grid.add_column()
    grid.add_row(f"[bold]{total}[/bold]", "total spans")
    grid.add_row(f"[green]{structural}[/green]", "[green]resolved structurally (free, deterministic)[/green]")
    grid.add_row(f"[yellow]{len(unresolved)}[/yellow]", "[yellow]sent to the LLM[/yellow]")
    grid.add_row(f"[bold yellow]{rescued}[/bold yellow]", "[bold yellow]rescued from unresolved by the LLM[/bold yellow]")
    if still_ambiguous:
        grid.add_row(f"[white]{still_ambiguous}[/white]", "[white]still ambiguous after the LLM[/white]")
    cost = in_tok * PRICE_IN + out_tok * PRICE_OUT
    grid.add_row(f"[cyan]{in_tok + out_tok}[/cyan]", f"[cyan]tokens used ({in_tok} in / {out_tok} out)[/cyan]")
    grid.add_row(f"[cyan]${cost:.5f}[/cyan]", f"[cyan]cost @ Haiku 4.5 ($1/$5 per 1M in/out)[/cyan]")
    console.print(grid)

    console.print()
    console.print(
        f"[bold green]Structure did {structural}/{total} for free; one LLM call rescued the"
        f" remaining {rescued} prose spans in {in_tok + out_tok} tokens (${cost:.5f}).[/bold green]\n"
    )


if __name__ == "__main__":
    main()
