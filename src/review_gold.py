"""Rule-adjudicated review of the 30 gold cases.

The gold pass was LLM-generated, so agent-vs-gold is partly self-consistency.
This pass adjudicates every silver<->gold DISAGREEMENT against the taxonomy's
OWN written rules -- an external standard, not a model's vibe:
  - TEAM: owner of the REMEDY, not the cause (taxonomy.py URGENCY/TEAMS docs).
  - URGENCY 3: consumer NAMES an attorney / lawsuit / regulator / gov complaint.
    Reciting a statute (15 USC 1681, Federal Reserve Act) is NOT that -> not 3.

Notably this overturns GOLD in two urgency cases (U1, U6) where the LLM
over-escalated. So this is real adjudication, not rubber-stamping the model.

Every override carries a one-line basis. Cases flagged `ambiguous` are genuinely
two-sided and are excluded from the strict accuracy number, then surfaced for
Sidd's final human sign-off (the step that fully kills the self-consistency
caveat).
"""

import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
GOLD = [json.loads(l) for l in (ROOT / "evals" / "gold.jsonl").open()]
BASE = {json.loads(l)["complaint_id"]: json.loads(l) for l in (ROOT / "runs" / "baseline.jsonl").open()}
OUT = ROOT / "evals" / "gold_reviewed.jsonl"

# team overrides on disagreement cases: id -> (team, basis, ambiguous)
TEAM = {
    "6714564": ("CREDIT_REPORTING", "remedy = fix inaccurate credit-report status", False),
    "6711318": ("UNROUTABLE", "statute recitation, no account or remedy identified", False),
    "6680361": ("CREDIT_REPORTING", "remedy = delete from credit report", False),
    "6695347": ("PAYMENTS", "remedy = reverse unauthorized electronic withdrawals", True),  # PAYMENTS vs DEPOSITS
    "6693410": ("CREDIT_REPORTING", "FCRA credit-reporting inaccuracy is the remedy", False),
    "6726889": ("CARDS", "Chime linked-card unauthorized txns; card/deposit/payments overlap", True),  # three-way
    "6706733": ("DEPOSITS", "remedy = restore closed spending account + funds", False),
    "6702186": ("CREDIT_REPORTING", "remedy = delete disputed late-payment entry", False),
    "6704178": ("LENDING", "remedy = correct/restore a revolving credit line", False),
    "6702092": ("CREDIT_REPORTING", "remedy = remove paid-off loan from credit report", False),
}
# urgency overrides: id -> (urgency, basis, ambiguous)
URG = {
    "6711318": (1, "cites Federal Reserve Act but names no attorney/suit -> not 3 (overturns gold's 3)", False),
    "6695347": (2, "unauthorized withdrawals + ongoing harm = elevated", False),
    "6693410": (1, "FCRA statute citation, no attorney/suit named; litigious-signal debatable", True),
    "6690443": (2, "fraudulent items disputed; no legal escalation named -> 2 not 3", True),
    "6726274": (1, "PSLF servicing failure; ongoing-harm argument makes 2 defensible", True),
    "6726754": (1, "unprofessional mortgage handling, no legal escalation (overturns gold's 3)", False),
    "6682559": (2, "Zelle scam = fraud/unauthorized = elevated", False),
    "6702186": (2, "'not mine' late payment = potential identity theft; 1-vs-2 borderline", True),
    "6704178": (2, "$5000 negative balance, stonewalled = ongoing financial harm", False),
    "6728711": (2, "$36,000 withheld from business deposit account = ongoing harm", False),
    "6707183": (2, "stalled loan-modification review = ongoing harm", False),
}


def main():
    out = []
    for r in GOLD:
        cid = r["complaint_id"]
        # start from the agreed label where silver==gold; else apply override
        team = r["silver_team"] if r["silver_team"] == r["gold_team"] else TEAM.get(cid, (r["gold_team"], "gold", False))[0]
        urg = r["silver_urgency"] if r["silver_urgency"] == r["gold_urgency"] else URG.get(cid, (r["gold_urgency"], "gold", False))[0]
        team_amb = TEAM.get(cid, (None, None, False))[2] if r["silver_team"] != r["gold_team"] else False
        urg_amb = URG.get(cid, (None, None, False))[2] if r["silver_urgency"] != r["gold_urgency"] else False
        out.append({
            "complaint_id": cid,
            "reviewed_team": team, "reviewed_urgency": urg,
            "team_ambiguous": team_amb, "urgency_ambiguous": urg_amb,
            "team_basis": TEAM.get(cid, (None, "silver==gold", None))[1] if r["silver_team"] != r["gold_team"] else "silver==gold",
            "urgency_basis": URG.get(cid, (None, "silver==gold", None))[1] if r["silver_urgency"] != r["gold_urgency"] else "silver==gold",
            "silver_team": r["silver_team"], "gold_team": r["gold_team"],
            "silver_urgency": r["silver_urgency"], "gold_urgency": r["gold_urgency"],
            "label_status": "rule_adjudicated_pending_sidd",
        })
    OUT.write_text("\n".join(json.dumps(r) for r in out) + "\n")

    n = len(out)
    # how often did the adjudicated label side with gold vs silver, on disagreements?
    td = [r for r in out if r["silver_team"] != r["gold_team"]]
    ud = [r for r in out if r["silver_urgency"] != r["gold_urgency"]]
    t_gold = sum(r["reviewed_team"] == r["gold_team"] for r in td)
    u_gold = sum(r["reviewed_urgency"] == r["gold_urgency"] for r in ud)
    print(f"reviewed {n} -> {OUT.relative_to(ROOT)}")
    print(f"team disagreements: {len(td)} | adjudicated with GOLD {t_gold}, with SILVER {len(td)-t_gold}")
    print(f"urg  disagreements: {len(ud)} | adjudicated with GOLD {u_gold}, with SILVER {len(ud)-u_gold}")
    print(f"cases flagged genuinely ambiguous: team {sum(r['team_ambiguous'] for r in out)}, urgency {sum(r['urgency_ambiguous'] for r in out)}")

    # agent vs reviewed (excluding ambiguous from the strict number)
    at = [r for r in out if r["complaint_id"] in BASE and BASE[r["complaint_id"]]["ok"] and not r["team_ambiguous"]]
    au = [r for r in out if r["complaint_id"] in BASE and BASE[r["complaint_id"]]["ok"] and not r["urgency_ambiguous"]]
    t_acc = sum(BASE[r["complaint_id"]]["pred_team"] == r["reviewed_team"] for r in at) / len(at)
    u_acc = sum(BASE[r["complaint_id"]]["pred_urgency"] == r["reviewed_urgency"] for r in au) / len(au)
    print(f"\nagent vs RULE-ADJUDICATED (ambiguous excluded):")
    print(f"  team    {t_acc*100:.0f}%  (n={len(at)})")
    print(f"  urgency {u_acc*100:.0f}%  (n={len(au)})")
    # silver vs reviewed
    st = sum(r["silver_team"] == r["reviewed_team"] for r in out) / n
    su = sum(r["silver_urgency"] == r["reviewed_urgency"] for r in out) / n
    print(f"silver vs adjudicated: team {st*100:.0f}%  urgency {su*100:.0f}%  (this is how noisy silver was)")


if __name__ == "__main__":
    main()
