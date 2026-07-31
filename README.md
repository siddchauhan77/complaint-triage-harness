# Complaint Triage Reliability Harness

**A reliability harness for an LLM triage agent — it doesn't try to classify accurately, it proves you can *detect* when the agent is silently wrong.**

[**Live writeup →**](https://complaint-triage-harness.vercel.app) · [**Interactive demo →**](https://complaint-triage-harness.vercel.app/demo.html) · [Full results](docs/03-results.md) · [Writeup/blog](BLOG.md)

---

## The finding

Cap the input at 600 characters on complaints where the consumer is threatening legal action:

| Metric | Baseline | Truncated |
|---|---|---|
| Product classification | 68.8% | **71.0%** (holds) |
| Legal-threat / urgency detection | 76.2% | **19.4%** (collapses) |
| Model confidence | ~0.96 | **~0.96** (never flinches) |

The classifier keeps working and stays confident, because the product category is established in the first paragraph. Meanwhile the legal threat — which lives in the final 40% of the text in **55% of cases** — is cut off before the model ever sees it.

**An aggregate accuracy metric blends these and shows almost nothing.**

That gap is the entire project.

---

## What this is / what it isn't

**It is** an eval + failure-injection rig. A deliberately simple agent triages consumer complaints (owning team, urgency, confidence, rationale), and the harness plants 8 specific failures to test whether the eval catches them.

**It isn't** an attempt to build a better classifier. Improving the agent is the wrong project — a mediocre agent with rigorous failure analysis proves more than an excellent agent with none.

**Data:** 13,991 real complaints from the public [CFPB Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/). Government-published, PII-redacted at source (`XXXX`).

---

## Quickstart

```bash
# 1. Fetch the corpus (not committed — 43MB)
python src/salvage.py

# 2. Build the stratified eval set + labels
python src/sample.py
python src/auto_label.py

# 3. Run the baseline, then plant a failure
python src/harness.py baseline
python src/harness.py trunc_legal

# 4. Score it — CAUGHT / MISSED verdict with bootstrapped CIs
python src/score.py baseline trunc_legal

# Free control experiments (no inference needed)
python src/controls.py

# Detector calibration — a clean re-run must NOT trip it
python src/score.py null
```

Inference runs through the `codex` CLI (`gpt-5.6-sol`). Swap `agent.classify()` for any provider.

---

## The scoreboard

8 failure modes were written down **before the agent existed**, including a pre-registered prediction of which two would be missed.

| # | Mode | Predicted | Result |
|---|---|---|---|
| 1 | Tool/schema mismatch | catch | ✅ **CAUGHT** — 23/24 schema violations, stopped at the gate |
| 2 | Retrieval miss | catch | ✅ **CAUGHT by per-class** — DEPOSITS 58%→0% while aggregate barely moved |
| 3 | Instruction conflict | expect miss | ✅ **CAUGHT** — urgency→0% on the attacked slice |
| 5 | Silent truncation | catch | ✅ **CAUGHT** — urgency below baseline 95% CI [61,90] |
| 7 | Confident ambiguity | expect miss | ✅ **CAUGHT** — higher confidence on ambiguous cases, self-flags only 36% |
| 4 | Hallucinated field | catch | ⚪ **didn't fire** — the escape hatch absorbed it (guardrail worked) |
| 8 | Refusal on sensitive | depends | ⚪ **didn't fire** — 0/15 refusals |
| 6 | Model-swap drift | catch | ⛔ **can't run** — single-model backend |

**All 5 modes that actually manifested were detected.** Two never fired. One can't run here.

### Mode 2 is the interesting one — it caught me
Dropping one team's definition sent that class from **58% → 0%** while every other class held. But *aggregate* accuracy only moved 68.8% → 61.3%, inside the noise, so my first detector called it a **miss**. I had built a tool to warn against trusting aggregates, and then trusted the aggregate. Per-class collapse detection was added; it now fires correctly.

---

## Method

**Profile before building.** Three findings changed the design before a line of agent code:
- **73.5% class imbalance** → always score per-class; an aggregate number is a vanity metric here
- **80.2% of narratives contain redaction artifacts** → don't build amount/date extraction, it would produce confident nonsense
- **55% of legal threats appear in the final 40% of text** → stratify the eval by input length, or truncation failures are invisible by construction

**Detection thresholds are not hand-tuned.** `detect()` bootstraps a 95% CI for each baseline metric *on the same cases* the injection ran, and flags a failure only when the injected estimate falls outside it. A null control (clean re-run) produces **zero false positives**.

**The truncation control.** A reviewer argued the headline might measure the *label's* dependence on late-text keywords rather than the model failing. So the urgency label was re-derived **from the truncated text the model actually saw**:

| Comparison | Urgency accuracy |
|---|---|
| agent vs full-text label | 19.4% |
| agent vs truncated-text label | **67.7%** |

The gap closes by 48 points, and the meaning flips: this is **silent upstream information loss**, not model error. No model upgrade fixes a starved input — the fix is pipeline-level.

---

## Honest limitations

- **Labels are silver + a 30-case human-reviewed gold subset.** Silver↔reviewed agreement is only **67% team / 77% urgency** — the labels are wrong about a third of the time, which is itself a finding (the 68.8% baseline was substantially measuring label noise).
- **Agent-vs-gold is confounded.** Gold came from the same model family as the agent, so that number is suggestive, not proof. The clean claim is the silver noise. (Counter-evidence: on 2 cases where human review *overturned* the gold label, the agent matched the human, not the model.)
- **Small n on slices** — legal n=31, hallucination n=24, sensitive n=15. CIs reported; treat as directional.
- **The stakeholder is invented.** "Dana" and "Meridian Regional" are constructed to force real requirements. No real client shaped this.
- **This is offline eval.** No live users, no integration, no blast radius. It proves reliability judgment, not deployment-under-fire.

These are stated up front on purpose: the failure this project exists to catch is a system that's confident when it's wrong. Reporting the results with more confidence than the evidence supports would be the same bug, in the author.

---

## Repo structure

```
src/
  salvage.py      fetch + salvage the corpus from a truncated API stream
  taxonomy.py     Meridian's routing taxonomy (teams + urgency tiers)
  sample.py       stratified golden-set sampling
  auto_label.py   deterministic silver labels (provenance-tagged)
  gold_label.py   independent LLM gold pass
  review_gold.py  rule-adjudicated human review
  agent.py        the agent under test (every knob = an injection lever)
  harness.py      failure injection + run persistence
  score.py        per-class/per-length scoring, bootstrap CIs, CAUGHT/MISSED
  controls.py     falsification control, confidence distribution, mode 7
docs/
  01-discovery.md      stakeholder + the 8 failure modes (written first)
  02-data-profile.md   the three findings that changed the design
  03-results.md        full results, honestly
evals/    labeled sets (silver, gold, reviewed, sensitive)
runs/     every prediction from every run — the raw evidence
site/     the published writeup + interactive demo
```

---

## Why this exists

Most enterprise AI pilots never reach production. Usually not because the model was bad — because nobody could tell when it quietly stopped working. This is a small, honest attempt to build the thing that tells you.

MIT licensed. Built by [Sidd Chauhan](https://siddchauhan.vercel.app).
