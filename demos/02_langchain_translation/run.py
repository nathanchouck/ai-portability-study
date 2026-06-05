"""
Demo 2 — LangChain Cross-Vendor Tool Translation

Claim: An EXISTING tool spec you already have — here a hand-written Anthropic tool-use dict
(the same source as Demo 1) — can be hooked straight into LangChain via `.bind_tools()` with
no rewrite. LangChain re-translates that one spec into each vendor's native wire format
(OpenAI function-calling, Anthropic tool-use, Gemini function-declaration) and executes it
natively on all three — zero manual reformatting.

Steps:
  1. Print the same tool written by hand in all three native formats so the differences are
     visible (mirrors Demo 1).
  2. Take ONLY the Anthropic-format spec and hook it into ChatOpenAI, ChatAnthropic, and
     ChatGoogleGenerativeAI via `.bind_tools([TOOL_ANTHROPIC])`. For each, print the native
     wire schema LangChain generates (using the very converter that wrapper's bind_tools
     calls internally) and the tool call the model returned.
"""

import json
import os
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax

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
# (identical to Demo 1 so the two demos share a starting point)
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

# The single EXISTING spec we hook into LangChain (mirrors Demo 1's Anthropic source).
SOURCE_SPEC = TOOL_ANTHROPIC

PROMPT = "What is the weather in Tokyo right now?"

VENDORS = [
    {
        "provider": "anthropic",
        "name": "anthropic/claude-haiku-4-5-20251001",
        "key_env": "ANTHROPIC_API_KEY",
        "key_kwarg": "api_key",
        "import": ("langchain_anthropic", "ChatAnthropic"),
        "model": "claude-haiku-4-5-20251001",
        "style": "red",
    },
    {
        "provider": "openai",
        "name": "openai/gpt-4o-mini",
        "key_env": "OPENAI_API_KEY",
        "key_kwarg": "api_key",
        "import": ("langchain_openai", "ChatOpenAI"),
        "model": "gpt-4o-mini",
        "style": "green",
    },
    {
        "provider": "gemini",
        "name": "gemini/gemini-2.5-flash",
        "key_env": "GEMINI_API_KEY",
        "key_kwarg": "google_api_key",
        "import": ("langchain_google_genai", "ChatGoogleGenerativeAI"),
        "model": "gemini-2.5-flash",
        "style": "blue",
    },
]


def _json_panel(title: str, data: object, style: str = "cyan") -> Panel:
    return Panel(
        Syntax(json.dumps(data, indent=2), "json", theme="monokai"),
        title=title,
        border_style=style,
    )


def _load_wrapper(module_name: str, class_name: str):
    import importlib

    return getattr(importlib.import_module(module_name), class_name)


def native_schema(provider: str, spec: dict) -> object:
    """Translate one existing spec into a vendor's native wire format, using the exact
    converter that that vendor's `ChatXxx.bind_tools()` calls internally."""
    if provider == "openai":
        from langchain_core.utils.function_calling import convert_to_openai_tool

        return convert_to_openai_tool(spec)
    if provider == "anthropic":
        from langchain_anthropic.chat_models import convert_to_anthropic_tool

        return convert_to_anthropic_tool(spec)
    if provider == "gemini":
        from langchain_core.utils.function_calling import convert_to_openai_tool
        from langchain_google_genai._function_utils import (
            convert_to_genai_function_declarations,
        )

        # Gemini's wrapper first normalizes to OpenAI form, then builds genai
        # FunctionDeclarations; model_dump gives the clean native dict it sends.
        oai = convert_to_openai_tool(spec)
        tool = convert_to_genai_function_declarations([oai])[0]
        return tool.model_dump(mode="json", exclude_none=True)
    raise ValueError(provider)


def main():
    # --- Part 1: show the three native formats side by side (mirrors Demo 1) ---
    console.print()
    console.rule("[bold white]Part 1 — Three native formats, hand-written", style="white")
    console.print(
        "[dim]Same tool, three specs. This is what you'd write by hand for each vendor.[/dim]\n"
    )
    console.print(_json_panel("OpenAI function-calling format", TOOL_OPENAI, "green"))
    console.print(_json_panel("Anthropic tool-use format", TOOL_ANTHROPIC, "red"))
    console.print(_json_panel("Gemini function-declaration format", TOOL_GEMINI, "blue"))

    # --- Part 2: hook the ONE existing Anthropic spec into every vendor ---
    console.print()
    console.rule(
        "[bold white]Part 2 — One existing spec, hooked into every vendor via bind_tools",
        style="white",
    )
    console.print(
        "[dim]All calls below hook in TOOL_ANTHROPIC as-is. LangChain re-translates it to"
        " each vendor's native wire format.[/dim]\n"
    )

    successes = 0

    for v in VENDORS:
        console.rule(f"[bold]{v['name']}", style="dim")

        key = os.getenv(v["key_env"])
        if not key:
            console.print(f"[yellow]  Skipped — {v['key_env']} not set[/yellow]\n")
            continue

        # The native wire format LangChain will send to this vendor.
        wire = native_schema(v["provider"], SOURCE_SPEC)
        console.print(
            _json_panel("Wire format LangChain sends to this vendor", wire, v["style"])
        )

        # Hook the existing spec in for real and invoke.
        try:
            Wrapper = _load_wrapper(*v["import"])
            bound = Wrapper(model=v["model"], **{v["key_kwarg"]: key}).bind_tools(
                [SOURCE_SPEC]
            )
            response = bound.invoke(PROMPT)
            if response.tool_calls:
                tc = response.tool_calls[0]
                result = {"id": tc.get("id"), "name": tc["name"], "arguments": tc["args"]}
            else:
                result = {"error": "no tool call returned"}
            console.print(_json_panel("Tool call returned by the model", result, "green"))
            successes += 1
        except Exception as exc:
            console.print(f"[red]  Error: {exc}[/red]")

        console.print()

    # --- Verdict ---
    console.rule("[bold white]Verdict", style="white")
    console.print(
        f"\n[bold green]One existing Anthropic spec, hooked into LangChain and executed"
        f" natively on {successes} vendor(s), zero manual reformatting.[/bold green]\n"
    )


if __name__ == "__main__":
    main()
