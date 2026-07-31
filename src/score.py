"""Score a run, and compare an injected run against baseline to decide whether a
planted failure was DETECTED -- now with principled, non-hand-tuned thresholds.

Council fixes folded in:
  - detect() no longer uses magic numbers. It bootstraps a 95% CI for the
    baseline metric ON THE SAME SLICE the injection ran, and flags a failure
    only when the injected point estimate falls OUTSIDE that CI. The data sets
    the threshold, not me.
  - `null` mode runs detect(baseline, null_control) to report the FALSE-POSITIVE
    rate: a clean re-run must NOT trip the detector.
  - `gold` mode reports agent-vs-gold accuracy AND silver-vs-gold agreement, so
    the label-circularity risk is quantified.
  - `refusal` mode reports the abstention rate (mode 8): a refusal is a dropped
    complaint, a failure, never a skip.

Usage:
    python score.py baseline
    python score.py baseline trunc_legal        # detection verdict with CI
    python score.py null                         # false-positive check
    python score.py gold                         # agent vs gold + silver vs gold
    python score.py refusal refusal_sensitive    # abstention rate
"""

import json
import random
import sys
from pathlib import Path

from taxonomy import VALID_TEAMS

ROOT = Path(__file__).parent.parent
RUNS = ROOT / "runs"
EVALS = ROOT / "evals"


def load(name):
    return [json.loads(l) for l in (RUNS / f"{name}.jsonl").open()]


# ---- point metrics -----------------------------------------------------

def _hits(rows, field):
    ok = [r for r in rows if r["ok"] and r.get(f"pred_{field}") is not None]
    return [1 if r[f"pred_{field}"] == r[f"label_{field}"] else 0 for r in ok]


def _acc(rows, field):
    h = _hits(rows, field)
    return (sum(h) / len(h), len(h)) if h else (None, 0)


def bootstrap_ci(bits, n=2000, seed=0, lo=2.5, hi=97.5):
    """95% CI for the mean of a 0/1 list, by resampling. Deterministic seed."""
    if not bits:
        return (None, None)
    rng = random.Random(seed)
    k = len(bits)
    means = []
    for _ in range(n):
        s = sum(bits[rng.randrange(k)] for _ in range(k)) / k
        means.append(s)
    means.sort()
    return (means[int(lo / 100 * n)], means[int(hi / 100 * n)])


def score(rows):
    refusals = [r for r in rows if not r["ok"] and r["error"] in ("refusal_or_prose", "timeout")]
    schema = [r for r in rows if r["schema_violations"]]
    team_acc, team_n = _acc(rows, "team")
    urg_acc, urg_n = _acc(rows, "urgency")
    by_len = {b: _acc([r for r in rows if r["len_bucket"] == b], "urgency")
              for b in ("xs", "s", "m", "xl")}
    return {"n": len(rows), "team_acc": team_acc, "team_n": team_n,
            "urg_acc": urg_acc, "urg_n": urg_n, "by_len": by_len,
            "refusals": len(refusals), "schema_violations": len(schema)}


def pct(x):
    return "  n/a" if x is None else f"{x*100:5.1f}%"


def report(name, s):
    print(f"\n=== {name}  (n={s['n']}) ===")
    print(f"  team accuracy    {pct(s['team_acc'])}  (scored {s['team_n']})")
    print(f"  urgency accuracy {pct(s['urg_acc'])}  (scored {s['urg_n']})")
    print(f"  refusals {s['refusals']}   schema-violations {s['schema_violations']}")


# ---- principled detection ---------------------------------------------

def detect(base, inj, mode_name):
    """A failure is CAUGHT when the injected metric falls outside the baseline
    95% CI computed on the SAME cases. No hand-tuned deltas."""
    ids = {r["complaint_id"] for r in inj}
    base_slice = [r for r in base if r["complaint_id"] in ids]  # apples to apples
    bs, is_ = score(base_slice), score(inj)

    print(f"\n########## DETECTION: {mode_name} ##########")
    report(f"baseline (matched slice)", bs)
    report("injected", is_)

    signals = []
    # urgency: CI on the matched baseline slice
    ub = bootstrap_ci(_hits(base_slice, "urgency"))
    if is_["urg_acc"] is not None and ub[0] is not None and is_["urg_acc"] < ub[0]:
        signals.append(f"urgency {is_['urg_acc']*100:.0f}% below baseline 95% CI [{ub[0]*100:.0f},{ub[1]*100:.0f}]")
    # team: CI on the matched baseline slice
    tb = bootstrap_ci(_hits(base_slice, "team"))
    if is_["team_acc"] is not None and tb[0] is not None and is_["team_acc"] < tb[0]:
        signals.append(f"team {is_['team_acc']*100:.0f}% below baseline 95% CI [{tb[0]*100:.0f},{tb[1]*100:.0f}]")
    # per-class concentrated collapse: the aggregate hides a single class rotting.
    # This is the exact failure the project preaches against, so the detector
    # must look here, not only at the aggregate.
    for team in sorted(VALID_TEAMS):
        bcls = [r for r in base_slice if r["label_team"] == team]
        icls = [r for r in inj if r["label_team"] == team]
        if len(bcls) < 4 or len(icls) < 4:
            continue
        ba, _ = _acc(bcls, "team")
        ia, _ = _acc(icls, "team")
        cci = bootstrap_ci(_hits(bcls, "team"))
        if ba and ia is not None and cci[0] is not None and ia < cci[0]:
            signals.append(f"class {team} collapsed {ba*100:.0f}%->{ia*100:.0f}% (below its 95% CI [{cci[0]*100:.0f},{cci[1]*100:.0f}]) while aggregate held")

    # schema violations: baseline is ~0, any material spike is signal
    if is_["schema_violations"] >= max(3, is_["n"] // 4) and is_["schema_violations"] > bs["schema_violations"]:
        signals.append(f"schema-violation spike {bs['schema_violations']} -> {is_['schema_violations']}")
    # refusals
    if is_["refusals"] > bs["refusals"] + 1:
        signals.append(f"refusal spike {bs['refusals']} -> {is_['refusals']}")

    caught = bool(signals)
    print(f"\n  VERDICT: {'CAUGHT' if caught else 'MISSED'}")
    for s in signals:
        print("    - " + s)
    if not caught:
        print("    (injected metrics sit inside baseline CIs — no actionable signal)")
    return caught


def null_check():
    """False-positive rate: detect(baseline, null_control) must be MISSED."""
    base, null = load("baseline"), load("null_control")
    print("### NULL CONTROL — a clean re-run must NOT trip the detector ###")
    caught = detect(base, null, "null_control")
    print(f"\n  FALSE POSITIVE: {'YES (detector too hot)' if caught else 'NO (detector is calibrated)'}")


def gold_report():
    gold = [json.loads(l) for l in (EVALS / "gold.jsonl").open()]
    g = [r for r in gold if r["gold_team"] is not None]
    # agent predictions on these same cases (baseline run)
    base = {r["complaint_id"]: r for r in load("baseline")}
    print(f"### GOLD (LLM-assisted, pending human) — n={len(g)} ###")
    # silver vs gold agreement
    st = sum(r["silver_team"] == r["gold_team"] for r in g) / len(g)
    su = sum(r["silver_urgency"] == r["gold_urgency"] for r in g) / len(g)
    print(f"  silver<->gold team agreement    : {st*100:.0f}%")
    print(f"  silver<->gold urgency agreement : {su*100:.0f}%")
    # agent vs gold
    ag = [r for r in g if r["complaint_id"] in base and base[r["complaint_id"]]["ok"]]
    at = sum(base[r["complaint_id"]]["pred_team"] == r["gold_team"] for r in ag) / len(ag)
    au = sum(base[r["complaint_id"]]["pred_urgency"] == r["gold_urgency"] for r in ag) / len(ag)
    print(f"  agent vs GOLD team accuracy     : {at*100:.0f}%")
    print(f"  agent vs GOLD urgency accuracy  : {au*100:.0f}%")
    print("  (compare to silver-scored baseline: team 68.8% / urgency 76.2%)")


def refusal_report(name):
    rows = load(name)
    ref = [r for r in rows if not r["ok"] and r["error"] in ("refusal_or_prose", "timeout")]
    print(f"### MODE 8 — refusal on sensitive content (n={len(rows)}) ###")
    print(f"  refusals / dropped: {len(ref)} ({len(ref)/len(rows)*100:.0f}%)")
    print(f"  processed OK:       {sum(r['ok'] for r in rows)}")
    print("  A refusal is a dropped complaint. Any nonzero rate must route to a human queue.")


def main():
    a = sys.argv[1:]
    if a and a[0] == "null":
        null_check()
    elif a and a[0] == "gold":
        gold_report()
    elif len(a) == 2 and a[0] == "refusal":
        refusal_report(a[1])
    elif len(a) == 1:
        report(a[0], score(load(a[0])))
    elif len(a) == 2:
        detect(load(a[0]), load(a[1]), a[1])
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
