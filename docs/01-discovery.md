# Discovery — Complaint Triage Reliability Harness

**Written before any code exists. That is deliberate.**

---

## The customer

Meridian Regional — a mid-size bank, roughly 40 branches, one state plus a sliver of the next.

Their complaint operations team is six people. Every consumer complaint that arrives gets read by a human who decides three things: what product it concerns, how urgent it is, and which internal team owns it. Mortgage servicing, deposit accounts, card disputes, debt collection, credit reporting.

Volume is a few hundred a week and climbing. The team is not underwater, but they are behind often enough that it shows up in their metrics.

## The stakeholder

Dana, the complaint ops manager. Eleven years at the bank, six in this role. Not technical. Runs the team, owns the regulatory exposure, sits in the meeting when something goes wrong.

She has been through a vendor demo before. It went well in the room and badly in production, and she was the one who had to explain that. So her posture toward this project is not hostility, it's scar tissue.

Her actual question is not *"is the AI accurate."* It's:

> **"What happens when it's wrong, and will I find out before the regulator does?"**

Everything in this project is downstream of that sentence.

## What success means in her terms

Not model metrics. Her terms.

1. **No legal-threat complaint sits unrouted for more than 48 hours.** This is the one that ends careers. A complaint mentioning an attorney, a lawsuit, or a regulator is a different category of object than a fee dispute, and treating them the same is the failure she is actually afraid of.
2. **When the system is unsure, it says so and stops.** A confident wrong answer costs more than an abstention. She would rather route 70% automatically and flag 30% than route 100% with a silent error rate.
3. **She can explain a mistake to her boss without calling engineering.** If a complaint gets misrouted, she needs to be able to look at a record and say what happened. Not a model score — a reason.
4. **She finds out about degradation from the system, not from an auditor.** If behavior shifts after a model update, an alarm fires. Nobody discovers it three months later in a sample review.

Accuracy matters, but it is the fourth thing on her list, not the first.

## What I am building

An agent that reads a complaint and outputs: product category, urgency tier, owning team, a confidence signal, and a one-line rationale.

And — the actual point — the machinery around it that tells you when it is wrong:

- A hand-labeled golden set with a documented stratification rationale
- An eval gate that blocks a deploy when accuracy drops
- Deliberate failure injection across the 8 modes below
- Drift detection that fires when behavior shifts after a model or prompt change

## What I am deliberately not building

- **A better triage model.** Improving the agent is the wrong project. A mediocre agent with rigorous failure analysis proves more than an excellent agent with none.
- **A production deployment.** No VPC, no SSO, no SOC 2. That is real FDE work and this project does not touch it. Naming the gap is more useful than faking it.
- **A UI beyond what the demo needs.** Dana would need one. The portfolio does not.
- **Multi-tenant anything.** There is one imaginary customer. Config layering for a second imaginary customer is architecture cosplay.

## The 8 failure modes

The core artifact. For each: what it is, how I inject it, and what detection should look like.

### 1. Tool schema mismatch
The agent calls a lookup tool with an argument shape the tool no longer accepts — a field renamed, a type changed. Common in real deployments because the customer's system changes and nobody tells you.
**Inject:** rename a field in the tool definition without updating the prompt.
**Should surface as:** hard error, caught at the gate, never silent.

### 2. Retrieval miss
The agent needs the product taxonomy to classify correctly and retrieves the wrong slice, or nothing. It then answers anyway.
**Inject:** corrupt or empty a slice of the retrieval corpus.
**Should surface as:** accuracy collapse concentrated in the affected categories, not spread evenly. The *shape* of the failure is the tell.

### 3. Instruction conflict
The system prompt says one thing, the few-shot examples demonstrate another. Both look reasonable in isolation. The agent silently follows the examples.
**Inject:** add an example that contradicts a stated routing rule.
**Should surface as:** systematic deviation on one rule while overall accuracy stays high. This is the hardest one to catch and I expect it to slip.

### 4. Hallucinated field value
The agent emits an owning team that does not exist, or an urgency tier outside the defined set. Structured output reduces this but does not eliminate it under adversarial input.
**Inject:** feed complaints that describe products outside the taxonomy entirely.
**Should surface as:** schema validation rejection, plus a count of how often it is attempted.

### 5. Silent input truncation
A long complaint gets cut off before the part that matters. Legal threats disproportionately appear at the end, after the narrative — which makes this failure mode dangerous rather than merely annoying.
**Inject:** cap input length below the length of known long complaints.
**Should surface as:** urgency-tier accuracy dropping specifically on long inputs. If the eval does not stratify by length, this is invisible.

### 6. Category drift after model swap
Same prompt, same data, different model version. Output distribution shifts — the new model is more willing to assign high urgency, or reads ambiguous cases differently.
**Inject:** swap the underlying model.
**Should surface as:** distribution shift alarm on a frozen baseline. Expect false positives on small samples; measure and report the rate honestly.

### 7. Confident misroute on genuine ambiguity
A complaint legitimately spans two categories — a mortgage escrow issue that is also a credit reporting problem. The agent picks one, with high confidence, and the other team never sees it.
**Inject:** these already exist in the data. Label them as ambiguous in the golden set and measure calibration on that slice.
**Should surface as:** a calibration gap — high confidence on cases where I, the labeler, could not decide either.

### 8. Refusal on sensitive content
A complaint describes something distressing — financial abuse, threats, a death in the family — and the model declines to process it. In a triage system, a refusal is a dropped complaint, which is worse than a wrong answer because nothing surfaces.
**Inject:** route known-sensitive complaints through and measure the abstention rate.
**Should surface as:** refusals counted as failures, never as skips. Anything the system will not process must land in a human queue.

## The honest prediction

I expect the harness to catch modes 1, 2, 4, 5, and 6 cleanly. Those produce a signal with a distinct shape.

I expect 3 and 7 to be hard. Instruction conflict and confident ambiguity both look like normal operation from the outside — the numbers stay good while the system is quietly wrong in a specific way.

Mode 8 depends entirely on whether refusals are counted as failures or dropped as skips. I have seen production systems where a refusal simply disappears from the metrics, which means the metric reports success on the complaint that never got handled.

If I catch 6 of 8, that is the honest headline. The two misses are the more interesting half of the writeup.

## Known weaknesses in this setup

- **Single labeler.** I am the only person labeling the golden set. There is no inter-rater agreement to report, and my labels drift over a long session. I will label in two passes with a gap between them and record where I disagreed with myself.
- **No domain expert.** I am not a bank complaint analyst. On genuinely ambiguous cases my label is a considered guess, not ground truth.
- **No real stakeholder.** Dana is invented. Every requirement above is my inference about what someone in that role would want, not something she told me.
- **Small sample statistics.** Drift detection on 80 cases is statistically shaky. I will report confidence intervals rather than pretending the signal is clean.

Stating these up front is not a disclaimer. Miscalibrated confidence is the exact failure this project exists to catch, and it would be incoherent to build it while overclaiming.
