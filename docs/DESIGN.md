# DataCourt design

## The problem we chose to solve

LLM agents can produce a confident but wrong root cause. DataCourt separates **arguing** from **deciding**. Agents may suggest and argue. Plain code decides what counts as evidence and calculates the confidence.

## Architecture

```
incident bundle
   │  bundle.py   the only file that knows the input format
   │  guard.py    mask secrets, quarantine instruction-like text
   ▼
Police     triage.py   real or false alarm, group alerts, severity, first affected component
   ▼
Detective  court.py    name up to 6 suspects, match playbooks, gather support
           agents.py   + LLM agent choosing its own read-only tools (optional)
   ▼
Defender   round 1: timing, lineage, cosmetic diffs, healthy runs after the change
           + LLM agent arguing the suspect is innocent (optional)
           round 2: does a stronger upstream suspect explain this one?
   ▼
Judge      confidence from evidence → root cause found, or inconclusive
   ▼
Fix Planner remedy.py  draft options from playbooks → challenge each with evidence → score
           + LLM Challenger adding objections (optional)
   ▼
Human gate gate.py     approve (recorded, never applied) · reject (next option) · investigate more

Files: approval.html, report.html, package.json, trace.json
```

## How the confidence is calculated

`confidence = for / (for + 1.5 + 2 × against)`, capped at `0.95 − 0.12 × missing items`

- Each claim has a weight. A direct signal, such as "the platform refused access", weighs up to 4. A similar past incident weighs 0.5. An LLM claim weighs 1.
- An LLM may widen a lead that the checks already show, but it cannot create or reverse one. If the checks alone rate another suspect equal or higher, the verdict is "inconclusive".
- A suspect with 2 or more points against it is cleared.
- A conviction needs at least 60%, and a lead of 10 points over the next uncleared suspect. Otherwise the verdict is inconclusive.

The number is a rule-based score, not a measured probability. We chose the weights by hand.

## Investigation framework

Generic checks run for every class: timing, lineage reach, shared identifiers between a diff and new errors, healthy runs after a change, and earlier upstream faults.

Playbooks add class knowledge. There are nine, plus `unknown`, the fallback for anything that matches none. Each one is a YAML file:

```yaml
id: licence
name: Licence problem
signals:
  logs:
    - {pattern: "evaluation (mode|edition)", weight: 3, meaning: "the engine lost its licence"}
steps:
  - Check when the licence expired.
missing_hint: licence server log
```

Signals are broad vocabulary for a class. They are never tied to an incident ID, table name or expected answer. The generator changes names, times, sizes and wording to check this.

## Tools and guardrails

| Rule | How it is enforced |
|---|---|
| Read-only | Agents get 12 read tools and nothing else, in Level 2 as well. Any other name is blocked and logged. A test compares file hashes before and after |
| Evidence grounding | Every tool result gets an ID. A claim without a valid ID cannot be recorded. LLM quotes must appear word for word in that evidence |
| Untrusted data | Instruction-like text is quarantined at load time and reported as witness tampering |
| Sensitive data | Secrets, tokens, emails, phone and card numbers are masked before any agent or LLM sees them |
| Honest uncertainty | Low scores, close rivals and missing sources lead to "inconclusive" with the missing items listed |
| Budget | At most 150 distinct tool calls and 5 steps per LLM agent. Tokens and time are recorded |
| Reproducible | Offline runs are deterministic. LLM runs use temperature 0 where the model allows it, and the trace is saved |
| Human gate | The case stops at `AWAITING_HUMAN_REVIEW`. Approval changes the status to `APPROVED_NOT_APPLIED` and does nothing else |

## Known limits

- Tested on synthetic incidents only, and in offline mode.
- One onset is assumed per incident. Two unrelated faults at once are not separated.
- Lineage must be supplied.
- The replay stands in for a live platform.

- Approver names are typed in. A real deployment needs a login.

## Level 2: the fix on trial

**Options.** If a change caused the fault, undoing it is one option, with a draft made by reversing the real diff. The playbook for the failure class adds its own. Containment and "wait and watch" are always listed for comparison.

**Challenge.** Code looks for reasons against each option, and each reason cites evidence. Examples: a later edit to the same file, a draft that no longer fits the current file, a contract that another team changed on purpose, access that someone removed on purpose, or partly loaded rows that reprocessing would count twice.

**Score.** Removes the cause (45) + can be undone (25) + small scope (20) + diagnosis confidence (10) − 5 for each point of objection. The points were chosen by hand. The score ranks options and is not a probability.

**What gets recommended**

| Situation | Recommendation |
|---|---|
| Cause proven, fix known | The highest-scoring fix |
| Cause proven, class unknown | Limit the harm and escalate |
| Cause not proven | Collect the missing evidence. No fix is offered |
| False alarm | No action |

**Checks.** Limits come from the healthy level before this incident, plus or minus 20%, for each metric that moved.

**The gate**

| Rule | How it is enforced |
|---|---|
| Nothing is applied | There is no executor. A test searches the package for ways to run commands |
| Approve only what was read | A fingerprint covers the diagnosis, the option and the version. If any of them changes, the approval is refused |
| Named decisions | A name and a reason are required |
| Separate approver | The author of the change that caused the incident cannot approve the fix |
| Tamper evidence | Each decision includes the hash of the one before it |
| LLM limits | The LLM can only add objections, each with an exact quote. It cannot write, rank or approve a fix |
