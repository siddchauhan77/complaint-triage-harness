# I built an AI reliability harness, then had five critics try to break it

Here's a number that should scare anyone shipping AI into a regulated business.

On the dataset I've been working with, 14,000 real consumer complaints, one product category makes up 73.5% of everything. So an agent that ignores the complaint entirely and always guesses "credit reporting" scores 73.5% accuracy. It's useless, and it looks like a B-minus.

That's the whole problem with accuracy. It's the metric everyone reports and the one that lies to you first.

So I built a different thing. Not a better classifier. A rig whose only job is to catch the failure accuracy hides. I planted 8 failure modes on purpose to see if it would catch them. Then, because a tool that grades itself is worthless, I convened five adversarial critics to tear the whole thing apart.

Two of them caught me. This is what they found, and what I changed.

## The question that reorders everything

The setup is a diagnosis exercise. Picture a mid-size bank whose complaint-ops manager says her triage agent silently drops fields under load. She's not technical. She owns the regulatory exposure. She's sat through a vendor demo that killed it in the room and fell apart in production, and she was the one who had to explain that upstairs.

Her real question isn't "is the AI accurate." It's:

> "What happens when it's wrong, and will I find out before the regulator does?"

Accuracy is the fourth thing on her list. Detection is the first. Once you take that seriously, the whole project inverts. You stop optimizing the model and start building the thing that watches the model.

## What I built, before the critics showed up

I profiled the data first. Three findings changed the design before I wrote a line of the agent: the 73.5% imbalance (so score per-class, never aggregate), 80% of complaints are redacted (so don't build amount or date extraction, it's noise), and legal threats hide late (of 1,419 complaints that mention an attorney, 55% carry that signal in the final 40% of the text).

Then I wrote down 8 ways the agent would fail, before the agent existed, and pre-registered which 2 I expected to miss. That prediction is the honesty mechanism. You can't grade yourself after the fact and be trusted.

The first sweep looked clean. Three planted failures, three caught. I could have shipped that.

## Then I convened the council

Five critics, each with one job: a skeptic playing the hiring panel, a first-principles logician, a researcher checking my method against how real eval teams work, a contrarian arguing I built the wrong thing, and a bull arguing I'd under-sold it. I gave them the same brief and told them not to be polite.

The logician found the crack. My "golden" labels weren't gold, they were silver: team labels pulled from a lookup field, urgency labels from a keyword regex I wrote. His point was surgical. If the label depends on a keyword and the model reads the same keyword, then my headline truncation result (urgency dropping 76% to 19%) might be measuring the label's dependence on late text, not the model failing. I might have been grading my own regex.

He named the exact test to prove it. So I ran it.

## The test that made the finding better

I re-derived the urgency label from the truncated text the model actually saw, and re-scored.

Against the full-text label, the agent scored 19.4%. Against the truncated-text label, it scored 67.7%.

The gap closes by 48 points, and the meaning flips. This isn't the model being dumb. The model is mostly correct about what it was handed. The failure is silent information loss upstream. The pipeline starved the model of the sentence that mattered, and no model upgrade fixes a starved input. The fix is pipeline-level: scan the tail before you truncate.

That's a sharper finding than "the model failed," and it's the one Dana actually needs. The critic didn't weaken my result. He turned it into a better one.

## The moment my own tool caught me

Then the retrieval-miss test. I dropped one team's definition from the prompt, the way a real system loses a slice of its config, and expected that team's accuracy to collapse.

It did. Deposits accuracy went from 58% to 0%. Every one of those complaints misrouted.

But my detector called it a miss. Because I was checking aggregate accuracy, and aggregate only moved from 68.8% to 61.3%, which sits inside the noise. One entire category had rotted to zero and the top-line number shrugged.

That is the exact failure this whole project exists to warn about, and it caught me. I'd built a tool to preach "don't trust the aggregate" and then trusted the aggregate. I added per-class collapse detection, and now it catches deposits going to zero while the rest holds. The tool taught me its own lesson.

## Two failures that never happened, and why I'm reporting that

Two of the eight modes didn't fire at all.

The hallucination test should have forced the model to invent a team code. It didn't. Offered only three of eight teams, it used the valid "I can't route this" escape hatch nine times out of twenty-four and invented nothing. Those are safe misroutes to a human queue, not silent errors. A guardrail I'd built worked, so I report that instead of staging a hallucination to claim a catch.

The refusal test sent fifteen genuinely distressing complaints through. Zero refusals. The failure just didn't manifest on this model.

And one mode, drift detection, I can't run at all, because my backend authenticates a single model through a personal CLI. Naming that gap is more useful than faking it.

## The number that was worse than I said

The critics also caught me over-reading my own headline. I'd written that the agent was "confident when it's wrong," average 0.95. True, but incomplete. When I checked its confidence on the answers it got right, that was 0.97. The two barely differ.

So the real finding isn't "overconfident when wrong." It's that the confidence field is decorative. It sits near 0.96 whether the model is right or wrong, which means Dana can't use it as a signal at all. That's worse, and simpler, and I'd missed it until someone made me look.

## The label finding, and the review that kept me honest

The deepest fix came from the label attack. I built a small gold set by re-labeling 30 cases with a careful, full-context pass, then went back through every disagreement by hand and judged it against my own written routing rules. That review overturned my LLM labels twice, where the model had over-escalated a complaint to "legal" just because it cited a statute. So the review was real, not a rubber stamp.

The clean result: my silver labels agreed with the reviewed ones only 67% of the time on team, 77% on urgency. A third of my "ground truth" was wrong. One complaint reading "delete from credit report" was silver-labeled as a vehicle loan, off a bad source tag. The correct answer, and the agent's answer, was credit reporting, and my silver score penalized the agent for being right.

Against the reviewed labels the agent scores near-perfect on team. I'm not going to sell you that number, because I adjudicated those calls toward the same model family the agent belongs to, so it's confounded. I treat it as suggestive.

Here's the part I trust more. On the two cases where my review overturned the model's label, the model had said "legal" and I ruled "standard" because nobody named an attorney. The agent had also said "standard." Where the labeler was wrong, the agent was right. That's two data points, not a headline, but it cuts against the idea that the agent is only agreeing with itself.

What survives all of it cleanly: my silver labels are wrong a third of the time, which means the accuracy number built on them was never trustworthy. Same thesis, proven from a second direction. Burying that would be the exact disease this project diagnoses.

## Why I won't give you a clean headline

I could tell you the harness caught every failure I threw at it. It would be a lie by omission.

The honest version: of the five failure modes that actually manifested, it caught all five, including one it missed until a critic made me fix it. Two modes never fired. One can't run here. The labels are silver, pending human review. The stakeholder is invented. The whole thing is offline eval with no live user and no blast radius.

I'm naming all of that on purpose. The failure this project exists to catch is a system that's confident when it's wrong. If I reported these results with more confidence than the evidence supports, I'd be the bug.

## The one lesson

If you're shipping AI into anything that matters, the deliverable was never "it works." It's "here's exactly how it fails, here's how you'll know before it costs you, and here's what I got wrong when I checked."

Build the thing that catches the failure. Then let someone try to break it. Then believe them.

---

Try the live demo, see the full 8-mode scoreboard, and read the code: https://complaint-triage-harness.vercel.app
