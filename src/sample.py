"""Build a stratified golden-set candidate pool.

Random sampling on this corpus yields ~59/80 credit-reporting cases and one
student loan (docs/02-data-profile.md). That set cannot detect the failures
we care about, so we stratify along the three axes where failures hide:

  1. team           -- rare categories are where misroutes concentrate
  2. narrative len  -- failure mode 5 lives in the long tail
  3. legal signal   -- 10% of corpus, but the highest-cost errors

Every selection rule here is a claim about where bugs live. Stated in code
so it can be argued with.
"""

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from taxonomy import cfpb_hint

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "complaints.jsonl"
OUT = ROOT / "evals" / "golden_candidates.jsonl"

SEED = 20260720
TARGET = 80

LEGAL = re.compile(
    r"\b(attorney|lawyer|lawsuit|sue|suing|litigation|legal action|court|"
    r"subpoena|arbitration|class action)\b",
    re.I,
)

# Per-team quota. Deliberately flat-ish rather than proportional: we buy
# statistical power on rare classes at the cost of precision on the
# dominant one. Credit reporting gets more only because it is genuinely
# heterogeneous internally.
QUOTA = {
    "CREDIT_REPORTING": 16,
    "COLLECTIONS": 12,
    "CARDS": 12,
    "DEPOSITS": 12,
    "MORTGAGE": 10,
    "LENDING": 10,
    "PAYMENTS": 8,
}


def length_bucket(n: int) -> str:
    if n < 200:
        return "xs"
    if n < 1000:
        return "s"
    if n < 4000:
        return "m"
    return "xl"


def late_legal_signal(text: str) -> bool:
    """Legal language appearing only in the final 40% of the narrative.

    These are the truncation landmines: cut the input and the signal is
    gone while the product classification still looks fine.
    """
    if not LEGAL.search(text):
        return False
    cut = int(len(text) * 0.6)
    return bool(LEGAL.search(text[cut:])) and not bool(LEGAL.search(text[:cut]))


def main() -> int:
    rows = [json.loads(line) for line in SRC.open()]
    rng = random.Random(SEED)

    for r in rows:
        r["team_hint"] = cfpb_hint(r["cfpb_product"])
        r["len_bucket"] = length_bucket(r["narrative_chars"])
        r["has_legal"] = bool(LEGAL.search(r["narrative"]))
        r["late_legal"] = late_legal_signal(r["narrative"])

    by_team = defaultdict(list)
    for r in rows:
        if r["team_hint"] != "UNROUTABLE":
            by_team[r["team_hint"]].append(r)

    picked = []
    for team, quota in QUOTA.items():
        pool = by_team.get(team, [])
        if not pool:
            print(f"WARN no candidates for {team}")
            continue

        # Within each team, force length diversity so mode 5 is detectable
        # inside every class rather than only in aggregate.
        by_len = defaultdict(list)
        for r in pool:
            by_len[r["len_bucket"]].append(r)

        chosen, seen = [], set()

        # Priority 1: late-legal cases. The highest-cost failure shape.
        late = [r for r in pool if r["late_legal"]]
        rng.shuffle(late)
        for r in late[: max(2, quota // 4)]:
            chosen.append(r)
            seen.add(r["complaint_id"])

        # Priority 2: at least one from each length bucket present.
        for bucket in ("xl", "m", "s", "xs"):
            for r in rng.sample(by_len[bucket], min(len(by_len[bucket]), 2)):
                if r["complaint_id"] not in seen and len(chosen) < quota:
                    chosen.append(r)
                    seen.add(r["complaint_id"])

        # Fill remainder at random from the team pool.
        rest = [r for r in pool if r["complaint_id"] not in seen]
        rng.shuffle(rest)
        for r in rest:
            if len(chosen) >= quota:
                break
            chosen.append(r)
            seen.add(r["complaint_id"])

        picked.extend(chosen[:quota])

    rng.shuffle(picked)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as fh:
        for r in picked:
            fh.write(
                json.dumps(
                    {
                        "complaint_id": r["complaint_id"],
                        "narrative": r["narrative"],
                        "narrative_chars": r["narrative_chars"],
                        "len_bucket": r["len_bucket"],
                        "has_legal": r["has_legal"],
                        "late_legal": r["late_legal"],
                        "cfpb_product": r["cfpb_product"],
                        "team_hint": r["team_hint"],
                        # left blank for the human pass
                        "label_team": None,
                        "label_urgency": None,
                        "label_ambiguous": None,
                        "label_note": None,
                    }
                )
                + "\n"
            )

    print(f"selected={len(picked)} -> {OUT}\n")
    print("by team:")
    for k, v in sorted(Counter(r["team_hint"] for r in picked).items()):
        print(f"  {v:3}  {k}")
    print("\nby length bucket:")
    for k in ("xs", "s", "m", "xl"):
        n = sum(1 for r in picked if r["len_bucket"] == k)
        print(f"  {n:3}  {k}")
    print(f"\nlegal signal present: {sum(1 for r in picked if r['has_legal'])}")
    print(f"late-legal (truncation landmines): {sum(1 for r in picked if r['late_legal'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
