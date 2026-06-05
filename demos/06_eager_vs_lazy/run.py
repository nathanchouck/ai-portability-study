"""
Demo 6 — Eager vs Lazy

Claim: Where classified content lands — embedded in tool descriptions vs exposed as
resources — has a measurable token cost at discovery time. The pointer/payload hybrid is the
cheapest option that still guarantees the model is aware of every constraint.

It classifies a skill (rule-based, offline) and assembles the `tools/list` discovery payload
THREE ways from the SAME classified spans:

    Eager   — all constraints, examples, and reasoning guidance embedded in tool descriptions.
    Lazy    — those live only as resources; tool descriptions are bare.
    Hybrid  — tool descriptions carry a one-line summary + a resource URI; full text in the
              resource.

Then it counts characters and estimates tokens (chars/4) for what the client receives at
discovery, the number of resources, and the worst case if every resource is also read.

    python demos/06_eager_vs_lazy/run.py                 # first skill found
    python demos/06_eager_vs_lazy/run.py raffle-winner-picker
    python demos/06_eager_vs_lazy/run.py skills/d3js

No API key required. No API calls.
"""

import json
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

# Make the shared classifier importable (it sits in demos/, one level up).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from classifier import (  # noqa: E402
    REPO_ROOT,
    available_skills,
    classify_skill,
    resolve_skill,
    short,
)

# Windows terminals/pipes can default to a legacy codepage (cp1252); force UTF-8.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

console = Console()


def est_tokens(text: str) -> int:
    """Rough token estimate: ~4 characters per token."""
    return (len(text) + 3) // 4


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        skill_path = resolve_skill(arg)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)

    skill_name = skill_path.parent.name
    meta, spans = classify_skill(skill_path)

    steps = [s for s in spans if s["label"] == "step"]
    constraints = [s for s in spans if s["label"] in ("constraint", "reasoning_guidance")]
    examples = [s for s in spans if s["label"] == "example"]
    movable = constraints + examples  # the classes whose placement we're comparing
    movable_texts = [s["text"] for s in movable]

    # Tools come from steps; if a skill has no discrete steps, the SAL still emits one tool
    # for the skill's main action — so the comparison always has a description carrier.
    if steps:
        tool_descs = [short(s["text"], 80) for s in steps]
    else:
        tool_descs = [f"Run the {skill_name} skill"]
    n_tools = len(tool_descs)

    names = ", ".join(p.parent.name for p in available_skills())
    console.print()
    console.rule("[bold white]Eager vs Lazy — placement cost at discovery", style="white")
    console.print(f"  [bold]Skill:[/bold] {meta.get('name', skill_name)}  ([dim]{skill_path.relative_to(REPO_ROOT)}[/dim])")
    console.print(
        f"  [dim]{n_tools} tool(s){' (synthetic — no discrete steps)' if not steps else ''}, "
        f"{len(constraints)} constraint(s), {len(examples)} example(s) to place.[/dim]"
    )
    console.print(f"  [dim]Available skills: {names}  ·  pass one as an argument[/dim]")

    # Resource metadata (uri + name) is what the client sees for resources at discovery —
    # the content itself is only paid for on read (worst case).
    res_meta = [
        {"uri": f"skill://{skill_name}/payload/{i}", "name": f"item-{i}"}
        for i in range(len(movable))
    ]
    payload_read_tokens = est_tokens("".join(movable_texts))  # cost if every resource is read

    # --- Eager: embed the full movable payload into EVERY tool description ---
    embed = ("\n\n" + "\n".join(movable_texts)) if movable_texts else ""
    eager_tools = [{"name": f"tool_{i}", "description": d + embed} for i, d in enumerate(tool_descs)]
    eager_payload = json.dumps({"tools": eager_tools, "resources": []})
    eager_discovery = est_tokens(eager_payload)
    eager = ("Eager", eager_discovery, 0, eager_discovery, "full (inline)")

    # --- Lazy: bare tool descriptions; movable content only as resources ---
    lazy_tools = [{"name": f"tool_{i}", "description": d} for i, d in enumerate(tool_descs)]
    lazy_payload = json.dumps({"tools": lazy_tools, "resources": res_meta})
    lazy_discovery = est_tokens(lazy_payload)
    lazy = ("Lazy", lazy_discovery, len(movable), lazy_discovery + payload_read_tokens, "[red]none[/red]")

    # --- Hybrid: one-line summary + pointer per tool; full text in resources ---
    summary = (
        f" [constraints: {len(constraints)}, examples: {len(examples)} —"
        f" see skill://{skill_name}/payload]"
    )
    hybrid_tools = [{"name": f"tool_{i}", "description": d + summary} for i, d in enumerate(tool_descs)]
    hybrid_payload = json.dumps({"tools": hybrid_tools, "resources": res_meta})
    hybrid_discovery = est_tokens(hybrid_payload)
    hybrid = ("Hybrid", hybrid_discovery, len(movable), hybrid_discovery + payload_read_tokens, "summary + count")

    # --- Comparison table ---
    table = Table(header_style="bold white")
    table.add_column("Strategy")
    table.add_column("Tokens at discovery", justify="right")
    table.add_column("# Resources", justify="right")
    table.add_column("Worst-case tokens", justify="right", header_style="bold white")
    table.add_column("Constraints seen at discovery")
    style = {"Eager": "yellow", "Lazy": "blue", "Hybrid": "green"}
    for name, disc, nres, worst, aware in (eager, lazy, hybrid):
        table.add_row(
            f"[{style[name]}]{name}[/{style[name]}]",
            f"{disc:,}",
            str(nres),
            f"{worst:,}",
            aware,
        )
    console.print()
    console.print(table)

    # --- Verdict ---
    console.print()
    console.rule("[bold white]Verdict", style="white")
    vs_eager = (1 - hybrid_discovery / eager_discovery) * 100 if eager_discovery else 0
    extra_vs_lazy = hybrid_discovery - lazy_discovery
    console.print(
        f"\n  Hybrid discovery is [green]{vs_eager:.0f}% cheaper[/green] than eager"
        f" ({hybrid_discovery:,} vs {eager_discovery:,} tokens), and only"
        f" [yellow]{extra_vs_lazy:,} tokens[/yellow] more than lazy —"
    )
    console.print(
        "  but unlike lazy, every tool still advertises that constraints exist (count +"
        " pointer), so the model is never blind to a rule it hasn't read."
    )
    console.print(
        "  [dim]Eager guarantees awareness too, but pays the full payload at discovery —"
        " multiplied across every tool. Lazy is cheapest but hides the rules.[/dim]\n"
    )


if __name__ == "__main__":
    main()
