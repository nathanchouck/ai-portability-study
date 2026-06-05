# Demo 1 — LiteLLM Cross-Vendor Tool Translation

**Claim proven:** One tool definition, written once in **Anthropic** format, is reshaped
into OpenAI's canonical format *natively by LiteLLM* and then executes natively on every
vendor's model — Anthropic, OpenAI, and Gemini — with zero manual reformatting.

## What it does

1. **Part 1 — Three native formats, hand-written.** Prints the same `get_weather` tool in
   OpenAI function-calling, Anthropic tool-use, and Gemini function-declaration formats so
   you can see the three specs genuinely differ.
2. **Part 2 — Anthropic shape → OpenAI shape.** Takes *only* the Anthropic-format tool and
   reshapes it into OpenAI's canonical format using LiteLLM's own Anthropic→OpenAI adapter
   (`AnthropicAdapter().translate_completion_input_params`) — the same translation path
   LiteLLM's `/v1/messages` compatibility layer uses. It then asserts the result is
   byte-identical to the hand-written OpenAI tool. No hand-rolled remapping.
3. **Part 3 — Routed to every vendor.** Sends that reshaped definition to
   `anthropic/claude-haiku-4-5-20251001`, `openai/gpt-4o-mini`, and
   `gemini/gemini-2.5-flash` via `litellm.completion()`. For each call it prints the wire
   format LiteLLM produced for that vendor and the tool call the model returned.

So the definition makes two portability hops, both done by LiteLLM: Anthropic `input_schema`
→ OpenAI `function.parameters` → back out to each vendor's native wire format
(`input_schema` for Anthropic, `function` for OpenAI, `function_declarations` for Gemini).

## Run

```
python demos/01_litellm_translation/run.py
```

Reads keys from `.env` (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`). Any vendor
whose key is missing is skipped with a printed note; the offline Part 1 and Part 2 reshape
still run.

## Captured output (real run, trimmed)

**Part 2 — the reshape LiteLLM performs:**

```
─── Part 2 — Anthropic shape reshaped into OpenAI shape by LiteLLM ───

Source — Anthropic tool-use format
{
  "name": "get_weather",
  "description": "Get the current weather for a location.",
  "input_schema": { "type": "object", "properties": { ... }, "required": ["location"] }
}

Reshaped by LiteLLM — OpenAI function-calling format
{
  "type": "function",
  "function": {
    "name": "get_weather",
    "parameters": { "type": "object", "properties": { ... }, "required": ["location"] },
    "description": "Get the current weather for a location."
  }
}

  ✓ Reshape is byte-identical to the hand-written OpenAI tool.
```

**Part 3 — the reshaped tool, executed natively on each vendor:**

```
─── anthropic/claude-haiku-4-5-20251001 ───
Wire format LiteLLM sends to this vendor → { "name": "get_weather", "input_schema": {...} }
Tool call returned by the model:
{ "id": "toolu_01Ky2LwYjYgjkQSypGrVjgV5", "name": "get_weather",
  "arguments": { "location": "Tokyo, Japan" } }

─── openai/gpt-4o-mini ───
Wire format LiteLLM sends to this vendor → { "type": "function", "function": {...} }
Tool call returned by the model:
{ "id": "call_aqSijYwEO2lbvuYZL7kcCMsF", "name": "get_weather",
  "arguments": { "location": "Tokyo, Japan" } }

─── gemini/gemini-2.5-flash ───
Wire format LiteLLM sends to this vendor → { "function_declarations": [ {...} ] }
Tool call returned by the model:
{ "id": "call_983076449dda49f99ee7ec3f9c97__thought__...", "name": "get_weather",
  "arguments": { "location": "Tokyo, Japan" } }

─── Verdict ───
One Anthropic-shaped tool, reshaped to OpenAI format by LiteLLM and executed
natively on 3 vendor(s), zero manual reformatting.
```
