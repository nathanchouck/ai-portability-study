# Tool Portability and Skill Adaptation Layer Demos

Six standalone scripts that accompany a whitepaper on cross-vendor tool portability and the Skill Adaptation Layer (SAL). Demos 1 and 2 take one tool definition and run it natively on Anthropic, OpenAI, and Gemini models. Demos 3 to 6 parse a Claude skill (`SKILL.md`) into typed spans, emit it as an MCP server, and measure the token cost of where classified content is placed.

## Setup

```
pip install -r requirements.txt
cp .env.example .env
```

Add keys to `.env`:

- `ANTHROPIC_API_KEY` (demos 1, 2, 4, and demo 5 with `--hybrid`)
- `OPENAI_API_KEY` (demos 1, 2)
- `GEMINI_API_KEY` (demos 1, 2)

A vendor whose key is missing is skipped with a printed note. Demos 3, 5 (default), and 6 run fully offline with no key.

Every demo is one `run.py`, executed from the repo root:

```
python demos/<name>/run.py [args]
```

## Skills

Demos 3 to 6 operate on any skill under `skills/`. Each skill is a directory with a `SKILL.md` (some bundle `references/`, `assets/`, or a script). Select a skill by name, directory, or `SKILL.md` path; with no argument the first skill found is used. Bundled skills:

- `pr-review`: explicit Intent / Steps / Constraints / Examples headers plus a `check_pr_diff.py` script. Classifies almost entirely by structure.
- `raffle-winner-picker`: numbered steps and fenced examples mixed with prose.
- `d3js`: large and prose heavy, many code blocks, a `references/` and `assets/` bundle.

The output excerpts below are trimmed from real runs.

---

## Demo 1: LiteLLM Cross-Vendor Tool Translation

**Goal.** Define `get_weather` once in Anthropic tool-use format, reshape it into OpenAI format with LiteLLM's native adapter, then route that one definition to Anthropic, OpenAI, and Gemini models.

**Parameters.** None. Reads `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`; skips any vendor whose key is absent.

**I/O.**

```
$ python demos/01_litellm_translation/run.py

─────── Part 2 — Anthropic shape reshaped into OpenAI shape by LiteLLM ────────
  ✓ Reshape is byte-identical to the hand-written OpenAI tool.

────── Part 3 — Reshaped definition, routed to every vendor via LiteLLM ───────

───────────────────── anthropic/claude-haiku-4-5-20251001 ─────────────────────
┌───────────────── Wire format LiteLLM sends to this vendor ──────────────────┐
│ [                                                                           │
│   {                                                                         │
│     "name": "get_weather",                                                  │
│     "input_schema": { "type": "object", "properties": {...} },              │
│     "type": "custom",                                                       │
│     "description": "Get the current weather for a location."                │
│   }                                                                         │
│ ]                                                                           │
└─────────────────────────────────────────────────────────────────────────────┘
┌────────────────────── Tool call returned by the model ──────────────────────┐
│ { "id": "toolu_019Pf2CjxaW5BPAf2mo4ycYf", "name": "get_weather",            │
│   "arguments": { "location": "Tokyo, Japan" } }                             │
└─────────────────────────────────────────────────────────────────────────────┘

───────────────────────────── openai/gpt-4o-mini ──────────────────────────────
  wire: { "type": "function", "function": {...} }
  tool call: { "id": "call_9hO9xDaJyrtGnNZvaHRRsGvA", get_weather, location="Tokyo, Japan" }

─────────────────────────── gemini/gemini-2.5-flash ───────────────────────────
  wire: { "function_declarations": [ {...} ] }
  tool call: { "id": "call_58aec4b7...__thought__...", get_weather, location="Tokyo, Japan" }

─────────────────────────────────── Verdict ───────────────────────────────────
One Anthropic-shaped tool, reshaped to OpenAI format by LiteLLM and executed
natively on 3 vendor(s), zero manual reformatting.
```

(The real run prints the full JSON wire schema for every vendor; the OpenAI and Gemini schemas are abbreviated above.)

**Interpretation.** LiteLLM reshapes the Anthropic `input_schema` into OpenAI `function` form, byte-identical to a hand-written OpenAI tool, then re-serializes it per vendor on the wire (`input_schema` for Anthropic, `function` for OpenAI, `function_declarations` for Gemini). All three models return the same `get_weather(location="Tokyo, Japan")` call from one definition.

---

## Demo 2: LangChain Cross-Vendor Tool Translation

**Goal.** Take an existing Anthropic-format tool spec dict and hook it into LangChain via `bind_tools`, then invoke `ChatAnthropic`, `ChatOpenAI`, and `ChatGoogleGenerativeAI`. Same claim as Demo 1, through LangChain instead of LiteLLM.

**Parameters.** None. Same three vendor keys as Demo 1.

**I/O.**

```
$ python demos/02_langchain_translation/run.py

───── Part 2 — One existing spec, hooked into every vendor via bind_tools ─────

───────────────────── anthropic/claude-haiku-4-5-20251001 ─────────────────────
  wire (LangChain generated): { "name": "get_weather", "input_schema": {...} }
  tool call: { "id": "toolu_01BVwuwJWyE7huvwL3GRtgx9", location="Tokyo, Japan" }

───────────────────────────── openai/gpt-4o-mini ──────────────────────────────
  wire: { "type": "function", "function": {...} }
  tool call: { "id": "call_AsszNK9itw2UbfQSZEeKjSBO", location="Tokyo, Japan" }

─────────────────────────── gemini/gemini-2.5-flash ───────────────────────────
┌──────────────── Wire format LangChain sends to this vendor ─────────────────┐
│ {                                                                           │
│   "function_declarations": [                                                │
│     { "name": "get_weather",                                                │
│       "parameters": {                                                       │
│         "properties": { "location": {"type": "STRING", ...},                │
│                         "unit": {"type": "STRING", "enum": [...]} },         │
│         "required": ["location"], "type": "OBJECT" } }                       │
│   ]                                                                         │
│ }                                                                           │
└─────────────────────────────────────────────────────────────────────────────┘
  tool call: { "id": "e1b1e7ba-9e3a-473b-b789-a0fd59e453a1", location="Tokyo, Japan" }

─────────────────────────────────── Verdict ───────────────────────────────────
One existing Anthropic spec, hooked into LangChain and executed natively on 3
vendor(s), zero manual reformatting.
```

(The real run prints the full wire schema panel for each vendor; only the Gemini panel is shown in full above.)

**Interpretation.** `bind_tools` re-translates the single Anthropic spec into each vendor's native wire format, read off the exact converter each `ChatXxx` wrapper uses internally: `input_schema` for Anthropic, `function` for OpenAI, `function_declarations` with `STRING`/`OBJECT` types for Gemini.

---

## Demo 3: SAL Classifier, Rule-Based

**Goal.** Classify `SKILL.md` spans using only structural cues (headers, fenced code blocks, lists, file-path references, leading always/never keywords). No model.

**Parameters.** `[skill]` (name, directory, or `SKILL.md` path; default is the first skill found). No API key.

**I/O.**

```
$ python demos/03_classifier_rulebased/run.py pr-review

────────────────────────── Rule-based SAL classifier ──────────────────────────
  Skill: code-review
  File:  skills\pr-review\SKILL.md

┌─────┬────────────────────────────┬─────────────┬────────────────────────────┐
│   # │ Span                       │ Class       │ Structural rule that fired │
├─────┼────────────────────────────┼─────────────┼────────────────────────────┤
│   1 │ Reviews a pull request ... │ intent      │ frontmatter description    │
│   3 │ Run `check_pr_diff.py` ... │ asset       │ file-path reference        │
│   4 │ Read each changed file ... │ unresolved  │ prose — no structural cue  │
│   7 │ Never report style issues  │ constraint  │ always/never keyword cue   │
│  10 │ markdown ## Bugs ...        │ example     │ fenced code block          │
└─────┴────────────────────────────┴─────────────┴────────────────────────────┘

─────────────────────────────────── Summary ───────────────────────────────────
 2  intent
 1  example
 1  asset
 2  constraint
 4  unresolved
10  total spans

4 of 10 spans (40%) could not be placed by structure alone.
These are the prose/ambiguous spans Demo 4 resolves with an LLM pass.
```

(Table trimmed to representative rows; the real run lists all 10 spans.)

**Interpretation.** Structure places intent, asset, constraint, and example deterministically and for free. Prose it cannot place is marked `unresolved` (40% here). That unresolved set is exactly what Demo 4 sends to the model.

---

## Demo 4: SAL Classifier, Hybrid

**Goal.** Run the same structural pass as Demo 3, then send only the `unresolved` spans to `claude-haiku-4-5` in one batched call for a final label.

**Parameters.** `[skill]` (same convention as Demo 3). Requires `ANTHROPIC_API_KEY`; exits cleanly if missing.

**I/O.**

```
$ python demos/04_classifier_hybrid/run.py pr-review

────────────────── Hybrid SAL classifier (structural + LLM) ───────────────────
  Structural pass placed 6 of 10 spans; 4 left unresolved.
  Sending 4 unresolved spans to claude-haiku-4-5-20251001 …

┌─────┬──────────────────┬───────────────┬─────────────┬────────────────────┐
│   # │ Span             │ Final class   │ Resolved by │ Detail             │
├─────┼──────────────────┼───────────────┼─────────────┼────────────────────┤
│   4 │ Read each ...    │ step          │ llm ▲       │ LLM classification │
│   7 │ Never report ... │ constraint    │ structural  │ always/never cue   │
│   8 │ If a finding ... │ constraint    │ llm ▲       │ LLM classification │
└─────┴──────────────────┴───────────────┴─────────────┴────────────────────┘

─────────────────────────────────── Summary ───────────────────────────────────
      10  total spans
       6  resolved structurally (free, deterministic)
       4  sent to the LLM
       4  rescued from unresolved by the LLM
     332  tokens used (289 in / 43 out)
$0.00050  cost @ Haiku 4.5 ($1/$5 per 1M in/out)

Structure did 6/10 for free; one LLM call rescued the remaining 4 prose spans
in 332 tokens ($0.00050).
```

(Table trimmed to representative rows; the real run lists all 10 spans with an `llm ▲` marker on rescued ones.)

**Interpretation.** Structure handled 6 of 10 spans for free; one batched call labeled the remaining 4 prose spans (3 steps and 1 constraint) for 332 tokens, about $0.0005. The cost line uses the actual `usage` token counts and Haiku 4.5 pricing.

---

## Demo 5: SAL Emitter

**Goal.** Map classified spans onto a FastMCP server: `step` to tool, `asset` and `example` to resource, `constraint` folded into tool descriptions, `intent` to server instructions plus one prompt. Display via an in-memory client, or serve over stdio.

**Parameters.**

- `[skill]`: which skill to emit (same convention as Demo 3).
- `--hybrid`: run the LLM pass over unresolved spans before emitting. Requires `ANTHROPIC_API_KEY`; makes a billed call. Falls back to rule-based with a note if no key.
- `--deploy`: serve the emitted server over the stdio MCP protocol via `mcp.run()` so an MCP client can connect. In this mode stdout is the JSON-RPC channel and all human output goes to stderr.

**I/O.**

```
$ python demos/05_emitter/run.py raffle-winner-picker

──────────────── Emitted MCP server: raffle-winner-picker-sal ─────────────────
  instructions (from intent): Picks random winners from lists, spreadsheets, or…

Tools (from steps)
┌──────────────────────────────────────┬──────────────────────────────────────┐
│ name                                 │ description                          │
├──────────────────────────────────────┼──────────────────────────────────────┤
│ step_1_random_selection_uses_crypto… │ 1. **Random Selection**: Uses ...    │
│ step_2_multiple_sources_works_with   │ 2. **Multiple Sources**: Works ...   │
│ step_3_multiple_winners_can_pick     │ 3. **Multiple Winners**: Can pick…   │
└──────────────────────────────────────┴──────────────────────────────────────┘
  (18 tools total)

Resources (from assets / examples / ambiguous)
┌─────────────────────────────────────────────────┬───────────┐
│ skill://raffle-winner-picker/examples/example-1  │ example-1 │
│ … (8 resources total)                            │           │
└─────────────────────────────────────────────────┴───────────┘

Prompts (from intent)
┌────────────────────────────────┬───────────────────────────────────────────┐
│ raffle_winner_picker_procedure │ How to run the raffle-winner-picker skill │
└────────────────────────────────┴───────────────────────────────────────────┘

──────────────────────────────── Lazy loading ─────────────────────────────────
  Listing the resources above did NOT load any payload. Reading
  skill://raffle-winner-picker/examples/example-1 now:
     [resource read] skill://raffle-winner-picker/examples/example-1 — 96 chars loaded lazily

──────────────────────────────── Emission summary ───────────────────────────────
18  tools (steps)
 8  resources (assets + examples + ambiguous)
 1  prompts (intent)
25  spans still unresolved — run with --hybrid to map them
```

(Tool and resource tables trimmed; the real run lists all 18 tools and 8 resources.)

**Interpretation.** Steps become tools, examples and assets become resources, intent becomes server instructions plus a procedural prompt. Resources are pointers: listing them loads nothing, and only `read_resource` triggers the loader (lazy loading). Skills whose steps are markdown headers rather than list items (for example `pr-review`) yield few tools under rule-based classification; `--hybrid` recovers them.

---

## Demo 6: Eager vs Lazy

**Goal.** Assemble the `tools/list` discovery payload three ways from the same classified spans and measure the token cost of each placement strategy.

**Parameters.** `[skill]` (same convention as Demo 3). No API key, no API calls.

**I/O.**

```
$ python demos/06_eager_vs_lazy/run.py raffle-winner-picker

───────────────── Eager vs Lazy — placement cost at discovery ─────────────────
  Skill: raffle-winner-picker
  18 tool(s), 0 constraint(s), 8 example(s) to place.

┌──────────┬─────────────────┬─────────────┬─────────────────┬────────────────┐
│ Strategy │ Tokens at       │ # Resources │ Worst-case      │ Constraints    │
│          │ discovery       │             │ tokens          │ seen at        │
│          │                 │             │                 │ discovery      │
├──────────┼─────────────────┼─────────────┼─────────────────┼────────────────┤
│ Eager    │           5,187 │           0 │           5,187 │ full (inline)  │
│ Lazy     │             523 │           8 │             768 │ none           │
│ Hybrid   │             874 │           8 │           1,119 │ summary + count│
└──────────┴─────────────────┴─────────────┴─────────────────┴────────────────┘

─────────────────────────────────── Verdict ───────────────────────────────────
  Hybrid discovery is 83% cheaper than eager (874 vs 5,187 tokens), and only
  351 tokens more than lazy — but unlike lazy, every tool still advertises that
  constraints exist (count + pointer), so the model is never blind to a rule it
  hasn't read.
```

**Interpretation.** Eager embeds the full payload in every tool description, so discovery cost scales with tool count (5,187 tokens across 18 tools). Lazy is cheapest at discovery (523 tokens) but the model is blind to constraints until it reads them. Hybrid puts a one-line summary and pointer in each tool: close to lazy at discovery, every constraint still visible.

---

## Connecting the Demo 5 server to Claude Desktop

`--deploy` serves the emitted skill as a real stdio MCP server, which Claude Desktop can launch and connect to.

1. Run the emitter once with `--deploy` to print a ready-to-paste config block (it is written to stderr):

   ```
   python demos/05_emitter/run.py raffle-winner-picker --deploy
   ```

   Copy the printed `mcpServers` block, then stop the process with Ctrl+C. You do not keep this process running; Claude Desktop launches its own copy from the config.

2. Open the Claude Desktop config file (create it if it does not exist):

   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`
   - macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`

3. Merge the block into the `mcpServers` object. The command is your Python interpreter and the args are the absolute script path, the skill name, and `--deploy`:

   ```json
   {
     "mcpServers": {
       "raffle-winner-picker-sal": {
         "command": "C:\\path\\to\\python.exe",
         "args": [
           "C:\\path\\to\\ai-portability-study\\demos\\05_emitter\\run.py",
           "raffle-winner-picker",
           "--deploy"
         ]
       }
     }
   }
   ```

   To emit the LLM-recovered steps as well, append `"--hybrid"` to `args` (this requires `ANTHROPIC_API_KEY` in the environment Claude Desktop launches with, and makes a billed call on startup).

4. Restart Claude Desktop. The skill's tools, resources, and prompt appear as a connected MCP server.

---

## Whitepaper mapping

- Translation works across vendors: Demos 1 and 2 run one tool definition natively on Anthropic, OpenAI, and Gemini.
- The SAL classifies and emits skills: Demos 3 and 4 classify `SKILL.md` spans (structural, then hybrid), and Demo 5 emits the result as a working MCP server.
- Placement has a measurable token cost: Demo 6 shows the hybrid pointer/payload model is the cheapest option at discovery that still keeps every constraint visible.
