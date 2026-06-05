"""
Shared structural SAL classifier — imported by Demo 3 (rule-based) and Demo 4 (hybrid).

Pure structure, no model: it reads a skill's SKILL.md, segments the markdown into logical
spans, and labels each by structural cue. Anything structure can't place is left
`unresolved` (Demo 4 then resolves those with an LLM). This module is UI-free; the demos own
their own `rich` rendering.
"""

import json
import re
from pathlib import Path

# demos/classifier.py -> parents[1] is the repo root.
REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO_ROOT / "skills"

# Colour per class, shared so both demos render consistently.
CLASS_STYLE = {
    "intent": "cyan",
    "step": "green",
    "example": "yellow",
    "asset": "blue",
    "constraint": "red",
    "reasoning_guidance": "bright_magenta",
    "ambiguous": "white",
    "unresolved": "magenta",
}

# always/never-style cues mark a constraint — but only when the span LEADS with the cue
# (constraints are imperative: "Never report…", "Do not suggest…", "Always validate…").
# A mid-sentence "…that do not affect…" should not trip it.
CONSTRAINT_LEAD_RE = re.compile(
    r"^[\s>]*(?:[-*+]\s+|\d+\.\s+)?\**(always|never|must not|must|don'?t|do not|avoid)\b",
    re.I,
)
# A bundled file: a path under references/assets/scripts, or a backticked filename.
ASSET_RE = re.compile(
    r"(?:references|assets|scripts)/[\w./-]+"
    r"|`[^`]+\.(?:md|js|jsx|ts|tsx|json|py|csv|tsv|txt|ya?ml|xlsx|html|svg)`",
    re.I,
)
# Header text implying an ordered procedure (used to read bullets as steps).
PROCEDURAL_HEADER_RE = re.compile(
    r"\b(how to|workflow|steps|usage|set ?up|getting started|procedure)\b", re.I
)
NUMBERED_RE = re.compile(r"^\d+\.\s")
BULLET_RE = re.compile(r"^[-*+]\s")


def available_skills() -> list[Path]:
    """Every SKILL.md under skills/, sorted by skill-dir name."""
    return sorted(SKILLS_DIR.glob("*/SKILL.md"))


def resolve_skill(arg: str | None) -> Path:
    """Resolve a CLI argument to a SKILL.md path. Accepts a skill name, a skill dir, a
    SKILL.md path, or nothing (first skill found). Raises FileNotFoundError with a helpful
    message; the caller renders it."""
    avail = available_skills()
    if not avail:
        raise FileNotFoundError(f"No skills found under {SKILLS_DIR}")

    if arg:
        cand = Path(arg)
        for opt in (cand, cand / "SKILL.md", SKILLS_DIR / arg / "SKILL.md", REPO_ROOT / arg):
            if opt.is_file():
                return opt.resolve()
        names = ", ".join(p.parent.name for p in avail)
        raise FileNotFoundError(f"Could not find a skill for '{arg}'. Available: {names}")

    return avail[0].resolve()


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Split leading `--- ... ---` YAML-ish frontmatter from the markdown body. Only the
    keys we care about (name, description) are extracted; no YAML dependency."""
    meta: dict = {}
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            block = text[3:end]
            body = text[end + 4 :]
            for line in block.splitlines():
                m = re.match(r"^([A-Za-z_-]+):\s*(.+)$", line)
                if m:
                    meta[m.group(1).strip()] = m.group(2).strip()
            return meta, body
    return meta, text


def segment(body: str) -> list[dict]:
    """Break the markdown body into logical spans, tracking the nearest header so list
    items can be read in context. Headers are kept as context only, not as content rows."""
    spans: list[dict] = []
    lines = body.split("\n")
    header = ""
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()

        # Fenced code block — collect through the closing fence.
        if stripped.startswith("```"):
            start = i
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                i += 1
            i += 1  # consume closing fence
            spans.append({"type": "code", "text": "\n".join(lines[start:i]), "header": header})
            continue

        if not stripped:
            i += 1
            continue

        # Header — update context, do not emit as content.
        if stripped.startswith("#"):
            header = stripped.lstrip("#").strip()
            i += 1
            continue

        # List item (numbered or bullet) — one span each.
        if NUMBERED_RE.match(stripped) or BULLET_RE.match(stripped):
            spans.append({"type": "list", "text": stripped, "header": header})
            i += 1
            continue

        # Otherwise a prose paragraph — gather consecutive plain lines.
        start = i
        while i < len(lines):
            s = lines[i].strip()
            if (
                not s
                or s.startswith("#")
                or s.startswith("```")
                or NUMBERED_RE.match(s)
                or BULLET_RE.match(s)
            ):
                break
            i += 1
        spans.append(
            {"type": "para", "text": " ".join(l.strip() for l in lines[start:i]), "header": header}
        )

    return spans


def classify_structural(span: dict, first_para_seen: list[bool]) -> tuple[str, str]:
    """Map a span to intent | step | example | asset | constraint | unresolved using only
    structural signals. Returns (label, rule_that_fired)."""
    text = span["text"]
    stype = span["type"]

    # Fenced code is always an example, even if it mentions a filename or 'never'.
    if stype == "code":
        return "example", "fenced code block"

    # Leading always/never-style cue → constraint.
    if CONSTRAINT_LEAD_RE.match(text):
        return "constraint", "always/never keyword cue"

    # Bundled file reference → asset.
    if ASSET_RE.search(text):
        return "asset", "file-path reference"

    if stype == "list":
        if NUMBERED_RE.match(text):
            return "step", "numbered list item"
        if PROCEDURAL_HEADER_RE.search(span["header"]):
            return "step", "bullet under procedural header"
        return "unresolved", "bullet list — needs semantic check"

    # Prose paragraph.
    if stype == "para":
        if not first_para_seen[0]:
            first_para_seen[0] = True
            return "intent", "opening overview paragraph"
        return "unresolved", "prose — no structural cue"

    return "unresolved", "no structural cue"


def classify_skill(skill_path: Path) -> tuple[dict, list[dict]]:
    """Run the full structural pass on a skill. Returns (meta, spans), where each span dict
    has: text, type, header, label, rule, resolved_by ('structural')."""
    text = skill_path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(text)

    spans: list[dict] = []
    # The frontmatter description is the skill's primary intent span.
    if meta.get("description"):
        spans.append(
            {
                "text": meta["description"],
                "type": "frontmatter",
                "header": "",
                "label": "intent",
                "rule": "frontmatter description",
                "resolved_by": "structural",
            }
        )

    first_para_seen = [False]
    for span in segment(body):
        label, rule = classify_structural(span, first_para_seen)
        spans.append({**span, "label": label, "rule": rule, "resolved_by": "structural"})

    return meta, spans


def short(text: str, n: int = 60) -> str:
    """One-line snippet for tables: collapse whitespace, drop leading markdown markers."""
    s = re.sub(r"\s+", " ", text).strip().strip("`#*->").strip()
    return (s[: n - 1] + "…") if len(s) > n else s


# ---------------------------------------------------------------------------
# Optional LLM pass — resolves the spans structure left `unresolved`.
# Shared by Demo 4 (hybrid classifier) and Demo 5 (emitter, --hybrid).
# Makes a billed Anthropic call; callers gate it behind a key check / flag.
# ---------------------------------------------------------------------------

LLM_MODEL = "claude-haiku-4-5-20251001"

# The labels the LLM may assign to a structurally-unresolved span.
LLM_LABELS = {"intent", "step", "example", "asset", "constraint", "reasoning_guidance", "ambiguous"}

LLM_PROMPT_HEADER = """\
You are classifying spans extracted from a Claude skill file (SKILL.md). Assign each span
exactly one label from this set:
- intent — what the skill is for, or when to use it
- step — an action or instruction in a procedure
- example — a concrete example of usage, input, or output
- asset — a reference to a bundled file or external resource
- constraint — a rule about what to always or never do
- reasoning_guidance — authored guidance on how to think through the task
- ambiguous — does not clearly fit any of the above

Respond with ONLY a JSON object mapping each span number to its label.
Example: {"1": "step", "2": "intent"}"""


def _parse_labels(text: str, n: int) -> list[str]:
    """Pull the JSON object out of the model's reply and return a label per span (1..n),
    defaulting anything missing or invalid to 'ambiguous'."""
    out: dict[int, str] = {}
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            for k, v in json.loads(m.group(0)).items():
                try:
                    idx = int(k)
                except (TypeError, ValueError):
                    continue
                out[idx] = v if v in LLM_LABELS else "ambiguous"
        except json.JSONDecodeError:
            pass
    return [out.get(i, "ambiguous") for i in range(1, n + 1)]


def llm_resolve(spans: list[dict]) -> tuple[int, int]:
    """Classify the given (structurally-unresolved) spans in ONE batched Anthropic call.
    Mutates each span in place: sets label, resolved_by='llm', rule. Returns
    (input_tokens, output_tokens). Requires ANTHROPIC_API_KEY; makes a billed call."""
    if not spans:
        return (0, 0)

    import anthropic

    listing = "\n".join(f"{i}. {short(s['text'], 220)}" for i, s in enumerate(spans, 1))
    prompt = f"{LLM_PROMPT_HEADER}\n\nSpans:\n{listing}"

    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=LLM_MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    text = "".join(block.text for block in resp.content if block.type == "text")
    labels = _parse_labels(text, len(spans))
    for span, label in zip(spans, labels):
        span["label"] = label
        span["resolved_by"] = "llm"
        span["rule"] = "LLM classification"
    return (resp.usage.input_tokens, resp.usage.output_tokens)
