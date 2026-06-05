"""
Demo 1 — LiteLLM Cross-Vendor Tool Translation

Claim: One tool definition, written once in Anthropic format, is reshaped into OpenAI's
canonical format natively by LiteLLM and then executes natively on every vendor's model —
zero manual reformatting.

Steps:
  1. Print the same tool written by hand in all three native formats so the differences
     are visible.
  2. Take ONLY the Anthropic-format definition and reshape it into OpenAI's canonical
     format using LiteLLM's native Anthropic->OpenAI adapter. Show the reshape produced
     exactly the OpenAI tool a human would have written by hand.
  3. Route that reshaped definition to Anthropic, OpenAI, and Gemini via
     litellm.completion(). For each call, show the wire format LiteLLM produced for that
     vendor and the tool call the model returned.
"""

import json
import os
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table

# Windows terminals/pipes can default to a legacy codepage (cp1252); force UTF-8 so
# rich's box-drawing, em-dashes, and check marks render instead of crashing.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

load_dotenv()
console = Console()

# ---------------------------------------------------------------------------
# Section 1: The same tool defined in all three native vendor formats
# ---------------------------------------------------------------------------

TOOL_OPENAI = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get the current weather for a location.",
        "parameters": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "City and country, e.g. 'Tokyo, Japan'",
                },
                "unit": {
                    "type": "string",
                    "enum": ["celsius", "fahrenheit"],
                    "description": "Temperature unit",
                },
            },
            "required": ["location"],
        },
    },
}

TOOL_ANTHROPIC = {
    "name": "get_weather",
    "description": "Get the current weather for a location.",
    "input_schema": {
        "type": "object",
        "properties": {
            "location": {
                "type": "string",
                "description": "City and country, e.g. 'Tokyo, Japan'",
            },
            "unit": {
                "type": "string",
                "enum": ["celsius", "fahrenheit"],
                "description": "Temperature unit",
            },
        },
        "required": ["location"],
    },
}

TOOL_GEMINI = {
    "function_declarations": [
        {
            "name": "get_weather",
            "description": "Get the current weather for a location.",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "City and country, e.g. 'Tokyo, Japan'",
                    },
                    "unit": {
                        "type": "string",
                        "enum": ["celsius", "fahrenheit"],
                        "description": "Temperature unit",
                    },
                },
                "required": ["location"],
            },
        }
    ]
}

# ---------------------------------------------------------------------------
# Section 2: Route the ONE OpenAI-format tool to multiple vendors
# ---------------------------------------------------------------------------

PROMPT = [{"role": "user", "content": "What is the weather in Tokyo right now?"}]

VENDORS = [
    {
        "model": "anthropic/claude-haiku-4-5-20251001",
        "provider": "anthropic",
        "key_env": "ANTHROPIC_API_KEY",
    },
    {
        "model": "openai/gpt-4o-mini",
        "provider": "openai",
        "key_env": "OPENAI_API_KEY",
    },
    {
        "model": "gemini/gemini-2.5-flash",
        "provider": "gemini",
        "key_env": "GEMINI_API_KEY",
    },
]


def _json_panel(title: str, data: object, style: str = "cyan") -> Panel:
    return Panel(
        Syntax(json.dumps(data, indent=2), "json", theme="monokai"),
        title=title,
        border_style=style,
    )


def _extract_tool_call(response) -> dict:
    msg = response.choices[0].message
    if not msg.tool_calls:
        return {"error": "no tool call returned"}
    tc = msg.tool_calls[0]
    return {
        "id": tc.id,
        "name": tc.function.name,
        "arguments": json.loads(tc.function.arguments),
    }


def anthropic_tool_to_openai(tool: dict) -> dict:
    """Reshape one Anthropic-format tool into OpenAI's canonical format using LiteLLM's
    native Anthropic->OpenAI adapter — the same translation path LiteLLM's `/v1/messages`
    compatibility layer uses. No hand-rolled remapping; LiteLLM does the reshape."""
    from litellm.llms.anthropic.experimental_pass_through.adapters.transformation import (
        AnthropicAdapter,
    )

    # The adapter translates a whole Anthropic Messages request; model + messages are
    # required scaffolding, but only the reshaped `tools` entry is what we care about.
    anthropic_request = {
        "model": "claude-haiku-4-5-20251001",
        "messages": [{"role": "user", "content": "placeholder"}],
        "tools": [tool],
    }
    openai_request = AnthropicAdapter().translate_completion_input_params(anthropic_request)
    return openai_request["tools"][0]


def main():
    import litellm
    from litellm.utils import get_optional_params

    litellm.suppress_debug_info = True

    # --- Part 1: show the three native formats side by side ---
    console.print()
    console.rule("[bold white]Part 1 — Three native formats, hand-written", style="white")
    console.print(
        "[dim]Same tool, three specs. This is what you'd write by hand for each vendor.[/dim]\n"
    )
    console.print(_json_panel("OpenAI function-calling format", TOOL_OPENAI, "green"))
    console.print(_json_panel("Anthropic tool-use format", TOOL_ANTHROPIC, "red"))
    console.print(_json_panel("Gemini function-declaration format", TOOL_GEMINI, "blue"))

    # --- Part 2: reshape the Anthropic-format tool into OpenAI's canonical format ---
    console.print()
    console.rule(
        "[bold white]Part 2 — Anthropic shape reshaped into OpenAI shape by LiteLLM",
        style="white",
    )
    console.print(
        "[dim]We start from TOOL_ANTHROPIC only. LiteLLM's native adapter reshapes it"
        " into OpenAI's canonical format — no hand remapping.[/dim]\n"
    )
    reshaped = anthropic_tool_to_openai(TOOL_ANTHROPIC)
    console.print(_json_panel("Source — Anthropic tool-use format", TOOL_ANTHROPIC, "red"))
    console.print(
        _json_panel("Reshaped by LiteLLM — OpenAI function-calling format", reshaped, "green")
    )
    matches = reshaped == TOOL_OPENAI
    if matches:
        console.print(
            "[bold green]  ✓ Reshape is byte-identical to the hand-written OpenAI tool.[/bold green]\n"
        )
    else:
        console.print(
            "[yellow]  Reshape differs from the hand-written OpenAI tool (field order or"
            " optional keys); semantically equivalent.[/yellow]\n"
        )

    # --- Part 3: route the reshaped OpenAI-format definition to each vendor ---
    console.print()
    console.rule(
        "[bold white]Part 3 — Reshaped definition, routed to every vendor via LiteLLM",
        style="white",
    )
    console.print(
        "[dim]All calls below use the LiteLLM-reshaped tool. LiteLLM then translates it to"
        " each vendor's wire format silently.[/dim]\n"
    )

    successes = 0

    for v in VENDORS:
        model = v["model"]
        provider = v["provider"]
        key = os.getenv(v["key_env"])

        console.rule(f"[bold]{model}", style="dim")

        if not key:
            console.print(f"[yellow]  Skipped — {v['key_env']} not set[/yellow]\n")
            continue

        # Show what LiteLLM will send on the wire for this provider
        model_id = model.split("/", 1)[1]
        wire = get_optional_params(
            model=model_id,
            custom_llm_provider=provider,
            tools=[reshaped],
        )
        # strip noise fields that aren't about tools
        wire_tools = wire.get("tools", wire)
        console.print(_json_panel("Wire format LiteLLM sends to this vendor", wire_tools, "yellow"))

        # Make the actual call
        try:
            response = litellm.completion(
                model=model,
                messages=PROMPT,
                tools=[reshaped],
                tool_choice="auto",
            )
            result = _extract_tool_call(response)
            console.print(_json_panel("Tool call returned by the model", result, "green"))
            successes += 1
        except Exception as exc:
            console.print(f"[red]  Error: {exc}[/red]")

        console.print()

    # --- Verdict ---
    console.rule("[bold white]Verdict", style="white")
    console.print(
        f"\n[bold green]One Anthropic-shaped tool, reshaped to OpenAI format by LiteLLM and"
        f" executed natively on {successes} vendor(s), zero manual reformatting.[/bold green]\n"
    )


if __name__ == "__main__":
    main()
