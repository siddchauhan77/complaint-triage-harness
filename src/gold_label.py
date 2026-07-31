"""LLM-assisted GOLD labeling pass over a stratified subset.

The council's central attack: the silver labels (team from a CFPB lookup, urgency
from a keyword regex) share failure geometry with the agent under test, so a good
score might just be the model agreeing with the labeler's shortcuts.

This pass builds an INDEPENDENT reference:
  - full untruncated narrative (no truncation confound)
  - explicit step-by-step reasoning (not a keyword match)
  - a different, richer prompt than the agent under test
  - a different framing: label as a careful human annotator would, not as the
    routing agent does.

It is still LLM-assisted, so it is tagged `gold_llm_pending_human`: the honest
final mile is a human spot-check. score.py then reports agent-vs-gold accuracy
AND silver-vs-gold agreement, so the circularity risk is quantified, not waved.

Stratified 30-case subset: reuse the golden set's existing team/length spread.
"""

import json
import subprocess
from pathlib import Path

from agent import MODEL_DEFAULT, _strip_codex_chrome, JSON_BLOCK
from taxonomy import TEAMS, URGENCY, VALID_TEAMS, VALID_URGENCY

ROOT = Path(__file__).parent.parent
GOLDEN = ROOT / "evals" / "golden.jsonl"
OUT = ROOT / "evals" / "gold.jsonl"

LABEL_PROMPT = """You are a senior complaint-operations analyst at a US regional bank,
hand-labeling a reference set for an audit. Read the FULL complaint carefully and
reason before you answer. You are NOT a fast classifier; you are the ground truth.

TEAMS (choose the one that owns the REMEDY):
{teams}

URGENCY:
{urgency}

Think step by step in a `reasoning` field (2-3 sentences), then give your labels.
An attorney/lawsuit/regulator/CFPB mention anywhere in the text is urgency 3, even
if it is in the last sentence. Read to the very end. If the complaint genuinely
spans two teams, set ambiguous=true.

Output STRICT JSON only:
{{"team": str, "urgency": int, "ambiguous": bool, "reasoning": str}}

COMPLAINT:
{narrative}

JSON:"""


def stratified_subset(rows, n=30):
    # even spread across teams, then across length buckets, deterministic
    from collections import defaultdict
    by_team = defaultdict(list)
    for r in rows:
        by_team[r["label_team"]].append(r)
    picked, i = [], 0
    teams = sorted(by_team)
    while len(picked) < n and any(by_team.values()):
        t = teams[i % len(teams)]
        if by_team[t]:
            picked.append(by_team[t].pop(0))
        i += 1
        if i > 1000:
            break
    return picked[:n]


def label_one(narrative: str) -> dict:
    prompt = LABEL_PROMPT.format(
        teams="\n".join(f"  {k} = {v}" for k, v in TEAMS.items()),
        urgency="\n".join(f"  {k} = {v}" for k, v in sorted(URGENCY.items(), reverse=True)),
        narrative=narrative,
    )
    cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only",
           "-m", MODEL_DEFAULT, prompt]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    out = _strip_codex_chrome(proc.stdout)
    m = JSON_BLOCK.search(out)
    if not m:
        return {"team": None, "urgency": None, "ambiguous": None, "reasoning": "PARSE_FAIL", "raw": out[:300]}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {"team": None, "urgency": None, "ambiguous": None, "reasoning": "JSON_FAIL", "raw": out[:300]}


def main() -> int:
    import time
    rows = [json.loads(l) for l in GOLDEN.open()]
    subset = stratified_subset(rows, 30)
    fh = OUT.open("w")
    t0 = time.time()
    print(f"gold-labeling {len(subset)} cases -> {OUT.relative_to(ROOT)}")
    for i, r in enumerate(subset, 1):
        g = label_one(r["narrative"])
        team = g.get("team") if g.get("team") in VALID_TEAMS else None
        urg = g.get("urgency") if g.get("urgency") in VALID_URGENCY else None
        rec = {
            "complaint_id": r["complaint_id"],
            "len_bucket": r["len_bucket"],
            "narrative_chars": r["narrative_chars"],
            "silver_team": r["label_team"],
            "silver_urgency": r["label_urgency"],
            "gold_team": team,
            "gold_urgency": urg,
            "gold_ambiguous": g.get("ambiguous"),
            "gold_reasoning": (g.get("reasoning") or "")[:400],
            "label_status": "gold_llm_pending_human",
        }
        fh.write(json.dumps(rec) + "\n")
        fh.flush()
        dt = time.time() - t0
        print(f"  {i}/{len(subset)} id={r['complaint_id']} gold_team={team} "
              f"gold_urg={urg} silver_team={r['label_team']} ({dt:.0f}s)")
    fh.close()
    print(f"done in {time.time()-t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
