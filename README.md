# Complaint Triage Reliability Harness

An evaluation system for detecting when an AI triage workflow becomes silently wrong while its aggregate score and confidence still look healthy.

![Complaint Triage Reliability Harness cover](assets/complaint-triage-cover-v2.png)

[Live case study](https://complaint-triage-harness.vercel.app) | [Interactive demo](https://complaint-triage-harness.vercel.app/demo.html) | [Full results](docs/03-results.md) | [Technical writeup](BLOG.md)

## 30-second brief

| Question | Answer |
| --- | --- |
| Who is this for? | An AI product, implementation, or operations team deciding whether a triage workflow is safe to release. |
| What is the costly problem? | A model can preserve aggregate accuracy while one high-risk slice collapses. Operators then receive confident, plausible, and wrong output. |
| What did I build? | A failure-injection harness that predeclares eight risks, runs a triage agent against public complaint data, scores slices and classes, and returns `CAUGHT` or `MISSED` with evidence. |
| What did it find? | All five failure modes that manifested were detected. One class fell from 58% to 0% while the aggregate moved only 7.5 points. Another test exposed a 48-point gap consistent with substantial upstream information loss. |
| What remains unproved? | Live-user behavior, production integration, multi-model drift, business impact, and deployment under real blast radius. |

## The finding

Cap complaint input at 600 characters on cases where the consumer threatens legal action:

| Metric | Matched legal-slice baseline | Truncated |
| --- | ---: | ---: |
| Product classification | 74.2% | 71.0% |
| Legal-threat detection | 77.4% | 19.4% |
| Mean model confidence | 0.97 | 0.94 |

Mean confidence stayed high after truncation, moving from 0.97 to 0.94. Product classification remained close because the product appeared early in the complaint. Legal-threat detection collapsed because 55% of legal threats appeared in the final 40% of the text.

Re-scoring against truncated-text labels raised urgency accuracy from 19.4% to 67.7%, closing 48.4 points of the gap. The control's reading is mixed, so the bounded conclusion is to inspect the input pipeline before blaming or replacing the model.

## Why a company pays for this

| Operating risk | Harness control | Value mechanism |
| --- | --- | --- |
| Aggregate metrics hide a concentrated failure | Per-class and per-slice scoring | Finds unsafe cohorts before release |
| Confidence looks authoritative but does not track correctness | Confidence-distribution checks | Stops confidence from becoming a false review signal |
| Schema drift reaches downstream tools | Contract validation at the gate | Blocks malformed handoffs before automation acts |
| Inputs lose critical context | Truncation injection and matched controls | Points the repair toward the pipeline instead of an unnecessary model swap |
| Eval thresholds fire on normal variation | Bootstrapped baseline intervals and a null control | Reduces noisy release alarms |

The commercial value would come from fewer silent incidents, faster root-cause analysis, and safer release decisions. This repository measures detector behavior, not avoided dollars or production outcomes.

## System architecture

```mermaid
flowchart LR
    A[13,991 public CFPB complaints] --> B[Profile and stratify]
    B --> C[Silver labels and reviewed subset]
    C --> D[Triage agent]
    D --> E[Baseline predictions]
    D --> F[Eight predeclared fault injections]
    E --> G[Per-class, per-slice, and confidence metrics]
    F --> G
    G --> H[Bootstrap baseline intervals]
    H --> I{Detector verdict}
    I -->|Caught| J[Evidence-linked failure report]
    I -->|Missed| K[Detector gap and revision]
    J --> L[Human release decision]
    K --> L
```

## Verified proof

| Evidence | Result | Where to inspect |
| --- | ---: | --- |
| Public complaint corpus | 13,991 records | [CFPB source](https://www.consumerfinance.gov/data-research/consumer-complaints/) and [data profile](docs/02-data-profile.md) |
| Failure modes declared before implementation | 8 | [Discovery brief](docs/01-discovery.md) |
| Failure modes that manifested | 5 | [Results](docs/03-results.md) |
| Manifested failures detected | 5 / 5 | [Scoreboard](docs/03-results.md) |
| Retrieval-miss class collapse | 58% to 0% | Per-class detector in `src/score.py` |
| Legal-threat detection under truncation | 77.4% to 19.4% | Matched legal slice in the `trunc_legal` run |
| Truncated-text control | 67.7% urgency accuracy | `src/controls.py` |
| False alarms on clean null rerun | 0 | Null control in [results](docs/03-results.md) |

## The failure modes

| Mode | Outcome |
| --- | --- |
| Tool or schema mismatch | Caught 23 of 24 schema violations and stopped at the gate |
| Retrieval miss | Caught a 58% to 0% collapse that aggregate accuracy hid |
| Instruction conflict | Caught urgency falling to 0% on the attacked slice |
| Silent truncation | Caught urgency outside the matched baseline interval |
| Confident ambiguity | Caught higher confidence on ambiguous cases with weak self-flagging |
| Hallucinated field | Did not fire because the `UNROUTABLE` escape hatch absorbed it |
| Refusal on sensitive input | Did not fire in the 15-case slice |
| Model-swap drift | Not run because the backend uses one model family |

## The engineering lesson

My first retrieval-miss detector trusted aggregate accuracy. It called the failure a miss because overall team accuracy moved from 68.8% to 61.3%, inside the baseline noise. The DEPOSITS class had fallen from 58% to 0%.

I added per-class collapse detection. The harness caught the same reasoning error it was built to expose: a stable average can hide a failed subgroup.

## Inspect it in five minutes

1. Open the [interactive demo](https://complaint-triage-harness.vercel.app/demo.html).
2. Compare the baseline with silent truncation.
3. Watch product accuracy hold while legal-threat detection collapses.
4. Open the [scoreboard](docs/03-results.md) and inspect the five manifested failures.
5. Read the limitations before treating any result as production evidence.

## Honest limitations

The project uses public, PII-redacted CFPB complaints. Labels combine deterministic silver labels with a 30-case reviewed subset. Silver-to-reviewed agreement is 67% for team and 77% for urgency, so label noise is material.

Slice sizes are small: legal `n=31`, hallucination `n=24`, and sensitive `n=15`. The stakeholder is constructed. The backend uses one model family. This is an offline evaluation with no live users, external integration, or production blast radius.

It proves failure-mode design, evaluation judgment, slice analysis, controls, and evidence reporting. It does not prove production reliability or business impact.

## Run locally

```bash
python src/salvage.py
python src/sample.py
python src/auto_label.py
python src/harness.py baseline
python src/harness.py trunc_legal
python src/score.py baseline trunc_legal
python src/controls.py
```

Inference runs through the `codex` CLI. Swap `agent.classify()` for another provider or production adapter.

Built by [Sidd Chauhan](https://siddchauhan.vercel.app) as evidence for AI Solutions Engineer, Forward Deployed Engineer, AI implementation, and evaluation-focused roles.

## Stakeholder pilot and handoff

[Read the pilot protocol, acceptance criteria and evidence boundaries](docs/PILOT-AND-HANDOFF.md). This is a portfolio prototype; organizational adoption and impact require an external pilot.
