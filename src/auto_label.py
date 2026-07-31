"""Auto-label the golden candidate pool into silver ground truth.

These are BOOTSTRAP labels, not hand labels. They exist so the scoring loop
can run today; a human correction pass is the documented next step (see the
single-labeler weakness in docs/01-discovery.md). Each label field carries a
provenance so the eval can distinguish "defensible" from "weak" ground truth:

  team     -> derived from the CFPB product via the Meridian mapping.
              Defensible: it's the customer's own product taxonomy, mapped.
  urgency  -> keyword heuristic over the full (untruncated) narrative.
              Medium: legal/harm language is fairly unambiguous.
  ambiguous-> team-keyword co-occurrence. WEAK by design and flagged as such.

Nothing here reads the model's output. Labeling the eval with the system you
are evaluating is the circular trap this project exists to avoid.
"""

import json
import re
from pathlib import Path

from taxonomy import cfpb_hint

ROOT = Path(__file__).parent.parent
SRC = ROOT / "evals" / "golden_candidates.jsonl"
OUT = ROOT / "evals" / "golden.jsonl"

# urgency 3 -- legal / regulatory escalation
LEGAL = re.compile(
    r"\b(attorney|lawyer|lawsuit|litigation|sue|suing|sued|court|legal action|"
    r"cfpb|regulator|attorney general|class action|subpoena|fdcpa|fcra|"
    r"file(?:d|ing)? (?:a )?complaint with)\b",
    re.I,
)
# urgency 2 -- elevated harm, no legal language
HARM = re.compile(
    r"\b(fraud|identity theft|unauthorized|stolen|scam|foreclosure|"
    r"repossess|repo|garnish|account (?:was )?frozen|wages|eviction|"
    r"discriminat)\b",
    re.I,
)

# team co-occurrence signals for the ambiguity heuristic
TEAM_SIGNALS = {
    "CREDIT_REPORTING": re.compile(r"\b(credit report|credit bureau|equifax|experian|transunion|inaccurate|dispute)\b", re.I),
    "COLLECTIONS": re.compile(r"\b(collection|collector|debt|owe|past due|charged off)\b", re.I),
    "CARDS": re.compile(r"\b(credit card|prepaid|card was|my card)\b", re.I),
    "DEPOSITS": re.compile(r"\b(checking|savings|deposit|overdraft|debit)\b", re.I),
    "MORTGAGE": re.compile(r"\b(mortgage|escrow|foreclos|loan modification)\b", re.I),
    "LENDING": re.compile(r"\b(auto loan|vehicle|student loan|payday|personal loan)\b", re.I),
    "PAYMENTS": re.compile(r"\b(wire|transfer|zelle|venmo|paypal|money order)\b", re.I),
}


def label_urgency(text: str) -> tuple[int, str]:
    if LEGAL.search(text):
        return 3, "legal_keyword"
    if HARM.search(text):
        return 2, "harm_keyword"
    return 1, "default"


def label_ambiguous(text: str, team: str) -> bool:
    # True when the narrative fires a DIFFERENT team's signal than its own,
    # which is a rough proxy for a complaint that spans two owners.
    hits = {t for t, rx in TEAM_SIGNALS.items() if rx.search(text)}
    hits.discard(team)
    return len(hits) >= 2  # conservative: needs 2 foreign signals


def main() -> int:
    rows = [json.loads(l) for l in SRC.open()]
    out = []
    for r in rows:
        text = r["narrative"]
        team = cfpb_hint(r["cfpb_product"])
        urg, urg_src = label_urgency(text)
        amb = label_ambiguous(text, team)
        r.update(
            label_team=team,
            label_urgency=urg,
            label_ambiguous=amb,
            label_source={"team": "cfpb_map", "urgency": urg_src, "ambiguous": "cooccurrence"},
            label_status="silver",  # <- never claim these are hand labels
        )
        out.append(r)

    OUT.write_text("\n".join(json.dumps(r) for r in out) + "\n")

    from collections import Counter
    print(f"labeled {len(out)} -> {OUT.relative_to(ROOT)}")
    print("team   :", dict(Counter(r["label_team"] for r in out)))
    print("urgency:", dict(Counter(r["label_urgency"] for r in out)))
    print("legal(3):", sum(r["label_urgency"] == 3 for r in out),
          "| elevated(2):", sum(r["label_urgency"] == 2 for r in out),
          "| standard(1):", sum(r["label_urgency"] == 1 for r in out))
    print("ambiguous:", sum(r["label_ambiguous"] for r in out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
