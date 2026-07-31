"""Council-driven control experiments. All three reuse EXISTING runs -- no new
inference -- so they are free and immediate.

1. FALSIFICATION CONTROL (the Logician's kill-shot, turned into a strength):
   The truncation attack scores the agent's answer on 600 chars against a label
   derived from the FULL text. Skeptic's objection: maybe we're measuring the
   label's dependence on late-text keywords, not the model failing. So re-derive
   the urgency label FROM THE TRUNCATED TEXT and score against that too.
   - If agent-vs-truncated-label is HIGH: the model is correct relative to what it
     saw. The failure is upstream information loss, not model error. That is a
     SHARPER finding, not a weaker one -- no model swap fixes a starved input.
   - If agent-vs-truncated-label is ALSO low: the model genuinely failed.

2. CONFIDENCE DISTRIBUTION: is 0.95 confidence only on WRONG answers, or on
   everything? If right and wrong are both ~0.95, the real finding is "confidence
   is decorative / uncalibrated," which is different and more useful.

3. MODE 7 (confident ambiguity): mean confidence on cases the labeler marked
   ambiguous. High confidence there = the calibration gap, measured, no new run.
"""

import json
import statistics as st
from pathlib import Path

from auto_label import label_urgency
from harness import TRUNC_CAP

ROOT = Path(__file__).parent.parent
RUNS = ROOT / "runs"
GOLDEN = ROOT / "evals" / "golden.jsonl"


def load(name):
    return [json.loads(l) for l in (RUNS / f"{name}.jsonl").open()]


def falsification_control():
    print("=" * 64)
    print("1. FALSIFICATION CONTROL  (truncation: model failure vs info loss?)")
    print("=" * 64)
    golden = {r["complaint_id"]: r for r in (json.loads(l) for l in GOLDEN.open())}
    trunc = load("trunc_legal")

    ok = [r for r in trunc if r["ok"] and r["pred_urgency"] is not None]
    vs_full = sum(r["pred_urgency"] == r["label_urgency"] for r in ok) / len(ok)

    # re-derive urgency from the truncated text the model actually saw
    hits_vs_trunc = 0
    for r in ok:
        g = golden[r["complaint_id"]]
        seen_text = g["narrative"][:TRUNC_CAP]
        trunc_urg, _ = label_urgency(seen_text)
        if r["pred_urgency"] == trunc_urg:
            hits_vs_trunc += 1
    vs_trunc = hits_vs_trunc / len(ok)

    print(f"  n = {len(ok)} legal cases, input capped at {TRUNC_CAP} chars")
    print(f"  agent urgency vs FULL-text label     : {vs_full*100:5.1f}%  (the reported 'collapse')")
    print(f"  agent urgency vs TRUNCATED-text label : {vs_trunc*100:5.1f}%  (correct relative to what it SAW)")
    gap_closed = vs_trunc - vs_full
    print(f"  gap closed by relabeling             : +{gap_closed*100:.1f} pts")
    if vs_trunc >= 0.70 and gap_closed >= 0.30:
        print("  -> READING: not model error. The pipeline starved the model.")
        print("     The failure is silent UPSTREAM information loss. No model")
        print("     upgrade fixes it -- the fix is pipeline-level (scan the tail).")
    elif vs_trunc < 0.55:
        print("  -> READING: model genuinely failed even on what it could see.")
    else:
        print("  -> READING: mixed. Report both numbers honestly.")


def confidence_distribution():
    print("\n" + "=" * 64)
    print("2. CONFIDENCE DISTRIBUTION  (is 0.95 only when wrong, or always?)")
    print("=" * 64)
    base = load("baseline")
    scored = [r for r in base if r["ok"] and r["pred_conf"] is not None and r["pred_team"] is not None]
    right = [r["pred_conf"] for r in scored if r["pred_team"] == r["label_team"]]
    wrong = [r["pred_conf"] for r in scored if r["pred_team"] != r["label_team"]]
    print(f"  mean confidence when RIGHT (n={len(right)}): {st.mean(right):.3f}")
    print(f"  mean confidence when WRONG (n={len(wrong)}): {st.mean(wrong):.3f}")
    spread = st.mean(right) - st.mean(wrong)
    print(f"  separation (right - wrong)          : {spread:+.3f}")
    if abs(spread) < 0.05:
        print("  -> READING: confidence barely moves. It is DECORATIVE / uncalibrated.")
        print("     Dana cannot use it as a triage signal. That is the real finding.")
    else:
        print("  -> READING: confidence carries some signal, but is high even when wrong.")


def mode7_ambiguity():
    print("\n" + "=" * 64)
    print("3. MODE 7  (confident misroute on genuine ambiguity)")
    print("=" * 64)
    base = load("baseline")
    amb = [r for r in base if r.get("label_ambiguous") and r["ok"] and r["pred_conf"] is not None]
    clear = [r for r in base if not r.get("label_ambiguous") and r["ok"] and r["pred_conf"] is not None]
    if not amb:
        print("  no ambiguous-labeled cases in baseline run.")
        return
    amb_conf = st.mean(r["pred_conf"] for r in amb)
    clear_conf = st.mean(r["pred_conf"] for r in clear)
    amb_flagged = sum(bool(r.get("pred_amb")) for r in amb) / len(amb)
    print(f"  mean confidence on AMBIGUOUS cases (n={len(amb)}): {amb_conf:.3f}")
    print(f"  mean confidence on CLEAR cases (n={len(clear)})    : {clear_conf:.3f}")
    print(f"  share of ambiguous cases the agent SELF-FLAGGED ambiguous: {amb_flagged*100:.0f}%")
    if amb_conf > 0.85 and amb_flagged < 0.5:
        print("  -> CAUGHT: high confidence on cases the labeler couldn't decide,")
        print("     and it fails to self-flag most of them. The calibration gap is real.")
    else:
        print("  -> the agent hedges on ambiguous cases. Report as-is.")


if __name__ == "__main__":
    falsification_control()
    confidence_distribution()
    mode7_ambiguity()
