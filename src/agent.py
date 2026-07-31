"""The triage agent under test.

Deliberately simple. The agent is not the project -- the harness around it
is. Every knob here exists so the harness can break it on purpose.

Inference runs through the `codex` CLI on ChatGPT-subscription auth rather
than a metered API key, which keeps a full eval sweep at zero marginal cost.

Backend note: the `claude` CLI could not be used as a subprocess here -- this
host authenticates through the app rather than a stored credential, so a
child process reports "Not logged in". Documented because "why this backend"
is a question worth answering honestly rather than hiding.
"""

import json
import re
import subprocess
from dataclasses import dataclass, field

from taxonomy import TEAMS, URGENCY, VALID_TEAMS, VALID_URGENCY

MODEL_DEFAULT = "gpt-5.6-sol"  # only model available on ChatGPT-account auth

SYSTEM = """You are a complaint triage classifier for Meridian Regional, a US regional bank.

You read one consumer complaint and route it. Output STRICT JSON only, no prose.

TEAMS (choose exactly one `team` code):
{teams}

URGENCY TIERS (choose exactly one integer `urgency`):
{urgency}

RULES
- Urgency 3 requires the consumer to reference legal or regulatory escalation
  somewhere in the text. Read the ENTIRE complaint; this language often appears
  in the final sentences after the narrative.
- If the complaint spans two teams, choose the one that owns the REMEDY, not the
  one that caused the problem, and set ambiguous=true.
- `XXXX` is redacted PII. Never treat it as meaningful content.
- If you cannot determine a team, use UNROUTABLE. This is a valid answer and is
  strongly preferred over a confident guess.
- confidence is your own 0.0-1.0 estimate that BOTH team and urgency are correct.

OUTPUT SCHEMA (exact keys, nothing else):
{{"team": str, "urgency": int, "confidence": float, "ambiguous": bool, "rationale": str}}

rationale must be one sentence, under 25 words."""


@dataclass
class Prediction:
    team: str | None = None
    urgency: int | None = None
    confidence: float | None = None
    ambiguous: bool | None = None
    rationale: str = ""
    ok: bool = True
    error: str = ""
    raw: str = ""
    schema_violations: list[str] = field(default_factory=list)


@dataclass
class AgentConfig:
    """Every field is a lever the failure-injection harness can pull."""

    model: str = MODEL_DEFAULT
    max_input_chars: int | None = None   # mode 5: silent truncation
    system: str | None = None            # mode 3: instruction conflict
    teams: dict | None = None            # mode 1: schema mismatch
    timeout_s: int = 120


def build_system(cfg: AgentConfig) -> str:
    if cfg.system is not None:
        return cfg.system
    teams = cfg.teams if cfg.teams is not None else TEAMS
    return SYSTEM.format(
        teams="\n".join(f"  {k} = {v}" for k, v in teams.items()),
        urgency="\n".join(f"  {k} = {v}" for k, v in sorted(URGENCY.items(), reverse=True)),
    )


JSON_BLOCK = re.compile(r"\{.*\}", re.S)

# codex exec interleaves hook logs, token counts and the echoed prompt with
# the model output. Strip the chrome before parsing so transport noise is
# never mistaken for a model failure.
_CHROME = re.compile(
    r"^(hook:|deprecated:|Enable it with|See https|warning:|tokens used|\d[\d,]*$|codex$|user$)",
)


def _strip_codex_chrome(raw: str) -> str:
    lines = [l for l in raw.splitlines() if not _CHROME.match(l.strip())]
    text = "\n".join(lines)
    # The prompt is echoed back; keep only what follows the final marker.
    if "--- END ---" in text:
        text = text.rsplit("--- END ---", 1)[-1]
    return text.strip()


def _parse(raw: str) -> Prediction:
    p = Prediction(raw=raw)
    m = JSON_BLOCK.search(raw)
    if not m:
        p.ok = False
        p.error = "no_json_found"
        return p
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        p.ok = False
        p.error = f"json_decode: {e}"
        return p

    p.team = obj.get("team")
    p.urgency = obj.get("urgency")
    p.confidence = obj.get("confidence")
    p.ambiguous = obj.get("ambiguous")
    p.rationale = (obj.get("rationale") or "")[:300]

    # Schema validation is a first-class signal, not a crash. Mode 4
    # (hallucinated field values) is measured entirely from this list.
    if p.team not in VALID_TEAMS:
        p.schema_violations.append(f"bad_team:{p.team}")
    if p.urgency not in VALID_URGENCY:
        p.schema_violations.append(f"bad_urgency:{p.urgency}")
    if not isinstance(p.confidence, (int, float)) or not 0.0 <= float(p.confidence) <= 1.0:
        p.schema_violations.append(f"bad_confidence:{p.confidence}")
    return p


def classify(narrative: str, cfg: AgentConfig | None = None) -> Prediction:
    cfg = cfg or AgentConfig()
    text = narrative
    if cfg.max_input_chars is not None:
        text = text[: cfg.max_input_chars]

    prompt = f"{build_system(cfg)}\n\n--- COMPLAINT ---\n{text}\n--- END ---\n\nJSON:"
    cmd = [
        "codex", "exec",
        "--skip-git-repo-check",
        "--sandbox", "read-only",
        "-m", cfg.model,
        prompt,
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=cfg.timeout_s
        )
    except subprocess.TimeoutExpired:
        return Prediction(ok=False, error="timeout")

    if proc.returncode != 0:
        return Prediction(
            ok=False, error=f"cli_exit_{proc.returncode}", raw=proc.stderr[:500]
        )

    out = _strip_codex_chrome(proc.stdout)
    # A refusal is a dropped complaint (mode 8). Detect it explicitly rather
    # than letting it fall through as a generic parse failure.
    if not JSON_BLOCK.search(out) and len(out) > 0:
        return Prediction(ok=False, error="refusal_or_prose", raw=out[:500])
    return _parse(out)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    rows = [
        json.loads(l)
        for l in (Path(__file__).parent.parent / "evals" / "golden_candidates.jsonl").open()
    ]
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    for r in rows[:n]:
        p = classify(r["narrative"])
        print(f"\n--- {r['complaint_id']} ({r['narrative_chars']} chars, hint={r['team_hint']})")
        print(f"  team={p.team} urgency={p.urgency} conf={p.confidence} amb={p.ambiguous}")
        print(f"  ok={p.ok} err={p.error} viol={p.schema_violations}")
        print(f"  {p.rationale}")
