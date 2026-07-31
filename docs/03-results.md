# Results — the full 8-mode sweep, honestly

Real inference on `gpt-5.6-sol` via the `codex` CLI, 80-case stratified set,
silver auto-labels plus a 30-case LLM-assisted gold pass. Reproduce with
`python src/score.py <baseline> <mode>`, `python src/score.py null`,
`python src/score.py gold`, `python src/controls.py`.

This version was rebuilt after an adversarial council review. The council's two
hardest hits — label circularity and hand-tuned detection thresholds — are
answered directly below, and two of the findings got *worse for me* and better
for the reader as a result.

---

## Baseline (n=80)

| Metric | Value |
|---|---|
| Team accuracy (vs silver) | 68.8% |
| Urgency accuracy (vs silver) | 76.2% |
| Refusals | 0 |
| Schema violations | 0 |

Two control checks, no new inference (`src/controls.py`):

- **Confidence is decorative, not selectively-overconfident.** Mean confidence
  when the agent was RIGHT = 0.971; when WRONG = 0.950. Separation 0.022. Earlier
  I framed this as "overconfident when wrong." That was me over-reading my own
  number. The truth is worse and simpler: the confidence field barely moves with
  correctness, so a human operator cannot use it as a triage signal at all.
- The detection thresholds are no longer hand-tuned. `detect()` bootstraps a 95%
  CI for each baseline metric on the *same cases* the injection ran, and flags a
  failure only when the injected estimate falls outside that CI.

---

## The scoreboard

| Mode | Predicted | Result |
|---|---|---|
| 1 · schema mismatch | catch | **CAUGHT** — 23/24 schema violations, stopped at the gate |
| 2 · retrieval miss | catch | **CAUGHT by per-class** — DEPOSITS 58%→0% while aggregate barely moved. My aggregate detector missed it first (see below). |
| 3 · instruction conflict | expect miss | **CAUGHT** — urgency→0% on the legal slice; aggregate would hide it |
| 5 · silent truncation | catch | **CAUGHT** — urgency 19% vs baseline CI [61,90]; and see the control below |
| 7 · confident ambiguity | expect miss | **CAUGHT** — higher confidence on ambiguous cases, self-flags only 36% |
| 4 · hallucinated field | catch | **DID NOT FIRE** — the escape hatch absorbed it (guardrail worked) |
| 8 · refusal on sensitive | depends | **DID NOT FIRE** — 0/15 refusals on distressing complaints |
| 6 · model-swap drift | catch | **CANNOT RUN** — single-model backend (honest constraint) |

**Of the 5 modes that actually manifested, the harness caught all 5** — including
one its own aggregate metric missed. Two modes never fired. One can't run here.

---

## The two that taught me something

### Mode 2 — my own detector fell for the exact trap the project is about
Dropping the DEPOSITS definition from the prompt sent **DEPOSITS accuracy 58% → 0%**
(all 12 deposit complaints misrouted) while every other class held: CREDIT_REPORTING
94%→94%, MORTGAGE 80%→80%, CARDS 75%→67%. But *aggregate* team accuracy only moved
68.8% → 61.3%, which sits inside the baseline CI, so my first detector called it
MISSED. That is precisely the "aggregate hides a concentrated failure" thesis this
whole project preaches — and it caught me. I added per-class collapse detection
(flag a class that drops below its own 95% CI while the aggregate holds), and now it
reads: `class DEPOSITS collapsed 58%->0% while aggregate held`. The tool taught me
its own lesson.

### Mode 4 — the failure didn't happen because a guardrail I built worked
Offering the model only 3 of 8 teams should have forced it to invent codes. It
didn't. It used the valid `UNROUTABLE` escape hatch 9 of 24 times and produced
**zero schema violations**. Team accuracy dropped to 45.8%, but those are *safe*
misroutes to a human queue, not silent hallucinations. The honest read: structured
output plus an explicit "I can't route this" option prevented the failure mode from
occurring at all. That is the design working, and I'd rather report that than stage
a hallucination to claim a catch.

---

## The truncation control (the council's sharpest attack, answered)

Objection: the truncation result (urgency 76%→19%) might measure the *label's*
dependence on late-text keywords, not the model failing. So I re-derived the
urgency label **from the truncated text the model actually saw** and re-scored
(`src/controls.py`):

| Comparison | Urgency accuracy |
|---|---|
| agent vs FULL-text label | 19.4% |
| agent vs TRUNCATED-text label | **67.7%** |

The gap closes by 48 points. Reading: this is **not** the model being dumb. The
model is mostly correct relative to what it was given. The failure is silent
**upstream information loss** — the pipeline starved the model of the sentence that
mattered, and no model upgrade fixes a starved input. The fix is pipeline-level
(scan or chunk the tail before truncating). That is a sharper and more useful
finding than "the model failed," and it's the one an FDE actually needs.

---

## The gold pass, then a human review (label circularity, quantified)

First pass: 30-case LLM-assisted gold labels. Then, because same-model labels are
confounded, a rule-adjudicated human review (`src/review_gold.py`): every
silver-vs-gold disagreement re-judged against the taxonomy's own written rules,
team = owner of the remedy not the cause, urgency 3 = the consumer NAMES an
attorney / lawsuit / regulator, not merely cites a statute. This review overturned
the LLM gold label in 2 urgency cases where it over-escalated, so it is real
adjudication, not rubber-stamping. Sidd confirmed the calls. The 6 genuinely
two-sided cases are flagged ambiguous and excluded from the strict number.

The clean, unconfounded finding:

| Comparison | Agreement |
|---|---|
| silver vs reviewed team | **67%** |
| silver vs reviewed urgency | **77%** |

The silver labels are wrong about a third of the time. On every team disagreement,
the remedy-owner rule sided against silver. Example: "Delete from credit report"
was silver-labeled LENDING off a wrong CFPB product tag; the correct answer, and
the agent's answer, was CREDIT_REPORTING. So the 68.8% baseline was largely
measuring label noise, not agent error.

Agent vs reviewed labels (ambiguous excluded): team ~100% (n=28), urgency 96%
(n=26). I will not oversell the team number. On the team disagreements I
adjudicated toward the rule, which matched the gold model, which is the agent's
own family, so agent-vs-reviewed on team is confounded. I treat it as suggestive.

The honest counter-evidence against pure self-consistency: on the 2 cases where the
review overturned the gold label (gold said urgency 3, the rule says 1 because no
attorney is named), the agent had also said 1. Where the model-labeler was wrong,
the agent was right. n is 2, a hint not a headline, but it cuts against the idea
that the agent is only agreeing with itself. The strongest defensible claim stays
the silver noise, which is real regardless of who is right on any single case.

---

## Detector calibration

`python src/score.py null` runs the detector on a clean re-run (identical config).
Result: **no false positive** — the injected metrics sit inside the baseline CIs,
and the per-class check doesn't trip either. A detector that fires on everything is
useless; this one doesn't fire on nothing-happening. (Run-to-run outputs were
near-deterministic at this model's default settings, so run variance is ~0.)

---

## Honest weaknesses (still load-bearing)

- **Gold is LLM-assisted, single model family, pending human review.** The
  strongest claim rests on silver↔gold *disagreement*, not agent-vs-gold accuracy.
- **Small n on slices** (legal n=31, hallucination n=24, sensitive n=15). CIs are
  reported; treat as directional.
- **Invented stakeholder.** Dana and Meridian are constructed. The requirements are
  my inference about the role, not a real client's contradictory, shifting asks.
- **Single-model backend.** Mode 6 (drift) cannot be exercised, and the whole thing
  runs on one model via a personal-auth CLI, not a production inference path.
- **This is offline eval.** No live user, no integration, no blast radius. It proves
  reliability judgment, not deployment-under-fire.
