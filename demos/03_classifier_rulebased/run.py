"""
Demo 3 — SAL Classifier, Rule-Based Only

Claim: A purely structural parser can classify much of a SKILL.md with no model involved —
fast, deterministic, free — and can also show exactly where structure alone is insufficient
(the `unresolved` spans, which Demo 4 then resolves with an LLM).

Works on ANY skill under ./skills/ — pass a skill name or path, or run with no argument to
classify the first skill found.

    python demos/03_classifier_rulebased/run.py                 # first skill found
    python demos/03_classifier_rulebased/run.py raffle-winner-picker
    python demos/03_classifier_rulebased/run.py skills/d3js
    python demos/03_classifier_rulebased/run.py path/to/SKILL.md

No API key required. The structural classifier itself lives in demos/classifier.py and is
shared with Demo 4.
"""

import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

# Make the shared classifier importable (it sits in demos/, one level up).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from classifier import (  # noqa: E402
    CLASS_STYLE,
    REPO_ROOT,
    available_skills,
    classify_skill,
    resolve_skill,
    short,
)

# Windows terminals/pipes can default to a legacy codepage (cp1252); force UTF-8 so
# rich's box-drawing and check marks render instead of crashing.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

console = Console()

MAX_ROWS = 80  # cap the printed table; summary counts always cover every span


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        skill_path = resolve_skill(arg)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)

    meta, spans = classify_skill(skill_path)

    try:
        rel = skill_path.relative_to(REPO_ROOT)
    except ValueError:
        rel = skill_path
    names = ", ".join(p.parent.name for p in available_skills())

    console.print()
    console.rule("[bold white]Rule-based SAL classifier", style="white")
    console.print(f"  [bold]Skill:[/bold] {meta.get('name', skill_path.parent.name)}")
    console.print(f"  [bold]File:[/bold]  {rel}")
    if meta.get("description"):
        console.print(f"  [bold]Intent (frontmatter):[/bold] [cyan]{short(meta['description'], 90)}[/cyan]")
    console.print(f"  [dim]Available skills: {names}  ·  pass one as an argument[/dim]\n")

    # --- Table ---
    table = Table(show_lines=False, header_style="bold white")
    table.add_column("#", justify="right", style="dim", width=3)
    table.add_column("Span", overflow="fold")
    table.add_column("Class", width=11)
    table.add_column("Structural rule that fired", style="dim")

    for idx, s in enumerate(spans[:MAX_ROWS], 1):
        style = CLASS_STYLE.get(s["label"], "white")
        table.add_row(str(idx), short(s["text"]), f"[{style}]{s['label']}[/{style}]", s["rule"])
    console.print(table)
    if len(spans) > MAX_ROWS:
        console.print(f"[dim]  … {len(spans) - MAX_ROWS} more spans not shown (counted in summary).[/dim]")

    # --- Summary ---
    counts: dict[str, int] = {}
    for s in spans:
        counts[s["label"]] = counts.get(s["label"], 0) + 1
    total = len(spans)
    unresolved = counts.get("unresolved", 0)

    console.print()
    console.rule("[bold white]Summary", style="white")
    summary = Table.grid(padding=(0, 2))
    summary.add_column(justify="right")
    summary.add_column()
    for label in ["intent", "step", "example", "asset", "constraint", "unresolved"]:
        if label in counts:
            style = CLASS_STYLE[label]
            summary.add_row(f"[{style}]{counts[label]}[/{style}]", f"[{style}]{label}[/{style}]")
    summary.add_row(f"[bold]{total}[/bold]", "[bold]total spans[/bold]")
    console.print(summary)

    pct = (unresolved / total * 100) if total else 0
    console.print()
    if unresolved:
        console.print(
            f"[magenta]{unresolved} of {total} spans ({pct:.0f}%) could not be placed by"
            " structure alone.[/magenta]"
        )
        console.print(
            "[dim]These are the prose/ambiguous spans Demo 4 resolves with an LLM pass.[/dim]\n"
        )
    else:
        console.print(
            "[green]Structure alone placed every span — this skill is cleanly formatted.[/green]\n"
        )


if __name__ == "__main__":
    main()
