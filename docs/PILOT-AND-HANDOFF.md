# Stakeholder handoff and pilot protocol
Status: offline portfolio prototype, not production-certified. Owner: Sidd Chauhan. 
## Evidence
13,991 public CFPB narratives form the source corpus; 80 stratified cases form the baseline. Five manifested fault types detected out of five; eight planned, two did not manifest, one untested. Legal slice n=31: detection 77.4% to 19.4% under truncation. Confidence 0.97 to 0.94. Labels noisy and single model family; see [results](03-results.md).
## Pilot
Sponsor: complaint operations manager. Technical owner: AI engineering lead. Approval: compliance and information security. Start with public or authorized de-identified examples only. No live routing, customer data transfer, or automatic release.
1. Agree on taxonomy, critical-case definition, independent human labels, and acceptance limits before evaluation.
2. Freeze a holdout set and fault cases not used to tune detectors. Compare existing evaluation to harness with randomized order, blind reviewers where feasible, and record time to correct diagnosis.
3. Record TP/FP/FN/TN for each fault family and critical-case recall, confidence intervals, reviewer disagreement, diagnosis time and cost. Include clean controls and multiple models where available.
4. Stop on privacy concern, missed critical defect or unacceptable false alerts; escalate to sponsor. No threshold changes after test start; changes require fresh holdout.
5. Sponsor decides reject, revise, or approve a limited shadow trial. Production integration requires separate security and compliance approval.
## Acceptance
Proposed pilot gates, subject to stakeholder agreement: zero missed critical seeded faults in the agreed holdout; report false alarms and uncertainty; complete evidence per decision; no unauthorized data. A zero-miss small sample does not prove zero production risk.
## Value
Potential avoided incident cost = baseline incident frequency * marginal preventable fraction * average attributable incident cost minus implementation and running costs. Do not infer avoided incidents from five fault types. Compare diagnosis times and actual labor costs; no savings currently established.
## Handoff
Demo: https://complaint-triage-harness.vercel.app/demo.html . Review results and limitations first. 
Record each run: case ID, fault, independent label, baseline verdict, harness verdict, elapsed minutes, evidence, reviewer, disposition. Never include customer identifiers in public artifacts.
Closeout: documented offline prototype; independent holdout and partner adoption pending.
