# Data profile — what the real corpus actually looks like

Working set: **13,991 CFPB complaints with narratives**, salvaged from a truncated API stream.

---

## Finding 0: the API ignores its own pagination

The CCDB search endpoint accepts `size` and `frm` and silently ignores both. Every bounded request streams the full result set until the connection dies mid-record.

This is not a bug I worked around and forgot. It is the first thing I would tell Dana's engineering team, and it shaped the ingest design: cut the stream deliberately, salvage complete records, count the fragments you drop. `src/salvage.py` reports `dropped_fragments=1` on every run — a number that should never silently become 40.

**FDE lesson:** the customer's API does not behave the way its documentation claims. Build ingest that degrades honestly instead of failing whole.

---

## Finding 1: severe class imbalance

| Count | Product |
|---|---|
| 10,285 | Credit reporting / repair / consumer reports |
| 1,054 | Debt collection |
| 866 | Credit card or prepaid card |
| 713 | Checking or savings account |
| 404 | Mortgage |
| 224 | Vehicle loan or lease |
| 220 | Money transfer / virtual currency |
| 116 | Payday / title / personal loan |
| 109 | Student loan |

**73.5% of the corpus is one category.**

A model that always answers "credit reporting" scores 73.5% accuracy while being useless. Any headline accuracy number on this data is meaningless without per-category breakdown.

This directly changes the golden set: a random 80-case sample would contain roughly 59 credit-reporting complaints and one student loan. **The golden set must be stratified by product, not sampled randomly.** Target is even coverage across categories, which means deliberately over-sampling the rare ones and reporting per-class accuracy rather than an aggregate.

---

## Finding 2: the truncation risk is real, and I can measure it

Failure mode 5 in the discovery doc predicted that silent input truncation would disproportionately destroy urgency detection, because legal threats tend to appear late in a narrative after the story is told.

That was a hypothesis written before looking at the data. Now measured:

- **1,419 complaints (10.1%)** mention an attorney, lawsuit, litigation, court, or legal action
- **778 of those 1,419 — 55% — have that signal in the final 40% of the text**

So more than half of all legal-threat complaints would lose their most important attribute under naive truncation, while the classifier keeps working and reports high confidence, because the product category is usually established in the first paragraph.

**This is the exact failure Dana is afraid of**, and the data confirms it is not hypothetical. The dangerous shape is that product accuracy stays high while urgency accuracy collapses — an aggregate metric hides it completely.

**Design consequence:** the eval set must stratify by narrative length, and urgency accuracy must be reported separately from product accuracy. Length buckets in the corpus:

| Count | Narrative length |
|---|---|
| 1,405 | under 200 chars |
| 8,016 | 200–1,000 |
| 4,150 | 1,000–4,000 |
| 420 | over 4,000 (max 31,737) |

The 4,000+ bucket is only 3% of volume but is where truncation bugs live.

---

## Finding 3: 80% of narratives contain redaction artifacts

**11,214 complaints (80.2%)** contain `XXXX` — the CFPB's PII scrubbing, which replaces names, dates, account numbers, and dollar amounts inline.

Real examples of what this does to meaning:

- dates become `XX/XX/XXXX`
- amounts become `$XXXX`
- company and person names vanish mid-sentence

A complaint reading *"I paid $XXXX on XX/XX/XXXX to XXXX and they never credited it"* has had most of its specifics removed. Any agent extracting amounts or dates from this corpus is extracting noise.

**Design consequence:** do not build fields the data cannot support. No amount extraction, no date extraction. Product, urgency, owning team, confidence, rationale — all of which survive redaction.

This is also a genuine production-parallel: Dana's real complaint text would have *more* PII, not less, which flips the problem from "the data is scrubbed" to "the data must be scrubbed before it reaches a model." Worth naming in the writeup as the thing that would change on a real deployment.

---

## What this profile changed

Three concrete design decisions, all made before writing the agent:

1. **Stratified golden set, per-class metrics.** Aggregate accuracy on this distribution is a vanity number.
2. **Urgency and product scored separately, with length stratification.** Otherwise failure mode 5 is invisible by construction.
3. **No extraction fields.** The redaction makes them unsupportable, and building them would produce confident nonsense.

Profiling before building is the whole job. Half of these would have been silent bugs discovered — or not discovered — after the fact.
