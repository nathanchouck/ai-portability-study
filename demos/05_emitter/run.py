"""
Demo 5 — SAL Emitter

Claim: A classified skill becomes a working MCP server exposing tools, resources, and
prompts — the Skill Adaptation Layer's output side.

It classifies a skill (rule-based by default; --hybrid adds the LLM pass) and maps the spans
onto a FastMCP server built in memory:

    step                       -> tool        (snake_case verb name)
    asset                      -> resource     skill://<skill>/files/<path>
    example                    -> resource     skill://<skill>/examples/<name>
    constraint / reasoning     -> folded into the relevant tool descriptions
    intent                     -> server instructions + one procedural prompt
    ambiguous                  -> resource, flagged
    unresolved (rule-based)    -> reported; run --hybrid to resolve into the above

The emission result (tool / resource / prompt lists) is printed on startup via an in-memory
client, and reading a resource logs a line so lazy loading is visible.

    python demos/05_emitter/run.py                      # first skill, rule-based (offline)
    python demos/05_emitter/run.py pr-review
    python demos/05_emitter/run.py raffle-winner-picker --hybrid   # billed LLM pass
    python demos/05_emitter/run.py raffle-winner-picker --deploy   # serve over stdio (MCP)

No API key required unless --hybrid is passed.

--deploy serves the emitted server over the stdio MCP protocol via `mcp.run()`, so it can be
connected to Claude Desktop (or any MCP client). In that mode stdout is the JSON-RPC channel,
so all human-readable output is redirected to stderr to avoid corrupting the protocol.
"""

import asyncio
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastmcp import Client, FastMCP
from fastmcp.prompts import Prompt
from fastmcp.resources import Resource
from fastmcp.tools import Tool
from rich.console import Console
from rich.table import Table

# Make the shared classifier importable (it sits in demos/, one level up).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from classifier import (  # noqa: E402
    ASSET_RE,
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

# Haiku 4.5 pricing (USD per token), for the optional --hybrid pass.
PRICE_IN = 1.00 / 1_000_000
PRICE_OUT = 5.00 / 1_000_000


def snake_name(text: str, used: set[str]) -> str:
    """A unique snake_case verb-ish tool name derived from a step's text."""
    words = re.findall(r"[A-Za-z0-9]+", text.lower())
    name = "_".join(words[:5]) or "step"
    if name[0].isdigit():
        name = "step_" + name
    name = name[:40]
    base, i = name, 2
    while name in used:
        name = f"{base}_{i}"
        i += 1
    used.add(name)
    return name


def asset_ref(text: str) -> str | None:
    """Pull the file path/filename out of an asset span."""
    m = ASSET_RE.search(text)
    return m.group(0).strip("`") if m else None


def make_tool_fn(step_text: str):
    def run_step() -> str:
        return step_text

    return run_step


def make_prompt_fn(body: str):
    def procedure() -> str:
        return body

    return procedure


def make_loader(payload: str, uri: str):
    """A resource loader that logs when read — so lazy loading is visible. The payload is
    NOT touched until a client actually reads the resource."""

    def load() -> str:
        console.print(f"[dim]    [resource read] {uri} — {len(payload)} chars loaded lazily[/dim]")
        return payload

    return load


def build_server(skill_name: str, skill_dir: Path, spans: list[dict]) -> tuple[FastMCP, int]:
    """Map classified spans onto a FastMCP server. Returns (server, unresolved_count)."""
    by = lambda label: [s for s in spans if s["label"] == label]  # noqa: E731

    intents = by("intent")
    steps = by("step")
    examples = by("example")
    assets = by("asset")
    constraints = by("constraint") + by("reasoning_guidance")
    ambiguous = by("ambiguous")
    unresolved = by("unresolved")

    # intent -> server instructions
    instructions = "\n\n".join(s["text"] for s in intents)

    # constraint / reasoning_guidance -> folded into every step tool's description
    folded = ""
    if constraints:
        folded = "\n\nConstraints & guidance:\n" + "\n".join(
            f"- {short(s['text'], 120)}" for s in constraints
        )
    if not steps and constraints:
        instructions += folded  # nowhere to fold them — surface in instructions instead

    mcp = FastMCP(name=f"{skill_name}-sal", instructions=instructions or None)

    # step -> tool
    used: set[str] = set()
    for s in steps:
        name = snake_name(s["text"], used)
        mcp.add_tool(
            Tool.from_function(make_tool_fn(s["text"]), name=name, description=short(s["text"], 120) + folded)
        )

    # example -> resource
    for i, s in enumerate(examples, 1):
        uri = f"skill://{skill_name}/examples/example-{i}"
        mcp.add_resource(
            Resource.from_function(
                make_loader(s["text"], uri), uri=uri, name=f"example-{i}", mime_type="text/markdown"
            )
        )

    # asset -> resource (load the bundled file from disk if we can find it)
    for i, s in enumerate(assets, 1):
        ref = asset_ref(s["text"]) or f"asset-{i}"
        on_disk = skill_dir / ref
        payload = on_disk.read_text(encoding="utf-8") if on_disk.is_file() else s["text"]
        uri = f"skill://{skill_name}/files/{ref}"
        mcp.add_resource(
            Resource.from_function(make_loader(payload, uri), uri=uri, name=ref, mime_type="text/markdown")
        )

    # ambiguous -> resource, flagged
    for i, s in enumerate(ambiguous, 1):
        uri = f"skill://{skill_name}/ambiguous/{i}"
        mcp.add_resource(
            Resource.from_function(
                make_loader(s["text"], uri), uri=uri, name=f"ambiguous-{i} (flagged)", mime_type="text/plain"
            )
        )

    # intent -> one procedural prompt
    proc = instructions + "\n\nSteps:\n" + "\n".join(
        f"{i}. {short(s['text'], 120)}" for i, s in enumerate(steps, 1)
    )
    prompt_name = re.sub(r"[^a-z0-9]+", "_", skill_name.lower()).strip("_") + "_procedure"
    mcp.add_prompt(
        Prompt.from_function(make_prompt_fn(proc), name=prompt_name, description=f"How to run the {skill_name} skill")
    )

    return mcp, len(unresolved)


async def run(skill_name: str, skill_dir: Path, spans: list[dict]):
    mcp, unresolved_count = build_server(skill_name, skill_dir, spans)

    async with Client(mcp) as client:
        tools = await client.list_tools()
        resources = await client.list_resources()
        prompts = await client.list_prompts()

        console.print()
        console.rule(f"[bold white]Emitted MCP server: {mcp.name}", style="white")
        if mcp.instructions:
            console.print(f"  [bold]instructions (from intent):[/bold] [cyan]{short(mcp.instructions, 100)}[/cyan]\n")

        tool_table = Table(title="Tools (from steps)", header_style="bold green", title_justify="left")
        tool_table.add_column("name", style="green")
        tool_table.add_column("description", overflow="fold", style="dim")
        for t in tools:
            tool_table.add_row(t.name, short(t.description or "", 70))
        console.print(tool_table if tools else "[dim]Tools: none (no numbered steps found — try --hybrid)[/dim]")

        res_table = Table(title="Resources (from assets / examples / ambiguous)", header_style="bold blue", title_justify="left")
        res_table.add_column("uri", style="blue", overflow="fold")
        res_table.add_column("name", overflow="fold", style="dim")
        for r in resources:
            res_table.add_row(str(r.uri), r.name or "")
        console.print(res_table if resources else "[dim]Resources: none[/dim]")

        prm_table = Table(title="Prompts (from intent)", header_style="bold magenta", title_justify="left")
        prm_table.add_column("name", style="magenta")
        prm_table.add_column("description", overflow="fold", style="dim")
        for p in prompts:
            prm_table.add_row(p.name, p.description or "")
        console.print(prm_table)

        # Lazy-load demonstration: nothing was read above; reading now fires the loader.
        if resources:
            uri = str(resources[0].uri)
            console.print()
            console.rule("[bold white]Lazy loading", style="white")
            console.print(
                f"  Listing the resources above did NOT load any payload. Reading [blue]{uri}[/blue] now:"
            )
            await client.read_resource(uri)
            console.print("  [dim]…the payload is fetched only on read — that's the lazy/pointer model (Demo 6).[/dim]")

    console.print()
    console.rule("[bold white]Emission summary", style="white")
    grid = Table.grid(padding=(0, 2))
    grid.add_column(justify="right")
    grid.add_column()
    grid.add_row(f"[green]{len(tools)}[/green]", "[green]tools (steps)[/green]")
    grid.add_row(f"[blue]{len(resources)}[/blue]", "[blue]resources (assets + examples + ambiguous)[/blue]")
    grid.add_row(f"[magenta]{len(prompts)}[/magenta]", "[magenta]prompts (intent)[/magenta]")
    if unresolved_count:
        grid.add_row(f"[yellow]{unresolved_count}[/yellow]", "[yellow]spans still unresolved — run with --hybrid to map them[/yellow]")
    console.print(grid)
    console.print(
        "\n[dim]This server runs in memory here; `mcp.run()` would serve it over stdio to a"
        " real MCP client.[/dim]\n"
    )


def deploy_stdio(skill_name: str, skill_dir: Path, spans: list[dict]):
    """Serve the emitted server over the stdio MCP protocol so an MCP client (e.g. Claude
    Desktop) can connect. stdout is the JSON-RPC channel — every human-readable line here
    goes to stderr (the `console` is already stderr-bound in --deploy mode)."""
    mcp, unresolved_count = build_server(skill_name, skill_dir, spans)
    script = Path(__file__).resolve()
    config = (
        '{\n'
        '  "mcpServers": {\n'
        f'    "{mcp.name}": {{\n'
        f'      "command": "{sys.executable}",\n'
        f'      "args": ["{script}", "{skill_name}", "--deploy"]\n'
        '    }\n'
        '  }\n'
        '}'
    )
    console.rule(f"[bold white]Serving {mcp.name} over stdio (MCP)", style="white")
    if unresolved_count:
        console.print(
            f"  [yellow]Note: {unresolved_count} spans are still unresolved (rule-based) and"
            " were not emitted — add --deploy --hybrid to map them first.[/yellow]"
        )
    console.print("  Add this to your Claude Desktop config, then restart Claude Desktop:")
    console.print(config.replace("\\", "\\\\"))
    console.print("  [dim]Waiting for an MCP client on stdin/stdout … (Ctrl+C to stop)[/dim]")
    # stdio is FastMCP's default transport; banner off to keep stdout clean for JSON-RPC.
    mcp.run(transport="stdio", show_banner=False)


def main():
    global console
    argv = sys.argv[1:]
    hybrid = "--hybrid" in argv
    deploy = "--deploy" in argv
    positional = [a for a in argv if not a.startswith("--")]
    arg = positional[0] if positional else None

    # In --deploy mode stdout carries the MCP JSON-RPC; send all logging to stderr instead.
    if deploy:
        console = Console(stderr=True)

    try:
        skill_path = resolve_skill(arg)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)

    skill_dir = skill_path.parent
    skill_name = skill_dir.name
    meta, spans = classify_skill(skill_path)

    names = ", ".join(p.parent.name for p in available_skills())
    console.print()
    console.rule("[bold white]SAL Emitter", style="white")
    console.print(f"  [bold]Skill:[/bold] {meta.get('name', skill_name)}  ([dim]{skill_path.relative_to(REPO_ROOT)}[/dim])")
    console.print(f"  [dim]Available skills: {names}  ·  pass one as an argument[/dim]")

    if hybrid:
        if not os.getenv("ANTHROPIC_API_KEY"):
            console.print("  [yellow]--hybrid requested but ANTHROPIC_API_KEY not set — using rule-based only.[/yellow]")
        else:
            unresolved = [s for s in spans if s["label"] == "unresolved"]
            console.print(f"  [dim]--hybrid: resolving {len(unresolved)} unresolved spans via LLM …[/dim]")
            in_tok, out_tok = llm_resolve(unresolved)
            cost = in_tok * PRICE_IN + out_tok * PRICE_OUT
            console.print(f"  [cyan]LLM pass: {in_tok + out_tok} tokens (${cost:.5f}).[/cyan]")
    else:
        console.print("  [dim]Classification: rule-based (offline). Pass --hybrid for the LLM pass.[/dim]")

    if deploy:
        deploy_stdio(skill_name, skill_dir, spans)
    else:
        asyncio.run(run(skill_name, skill_dir, spans))


if __name__ == "__main__":
    main()
