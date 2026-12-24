# DataCourt design (Level 1)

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
package.json + report.html + trace.json → stops, awaiting human review
```

## How the confidence is calculated

`confidence = for / (for + 1.5 + 2 × against)`, capped at `0.95 − 0.12 × missing items`

- Each claim has a weight. A direct signal, such as "the platform refused access", weighs up to 4. A similar past incident weighs 0.5. An LLM claim weighs 1.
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
| Read-only | Agents get 12 read tools and nothing else. Any other name is blocked and logged. A test compares file hashes before and after |
| Evidence grounding | Every tool result gets an ID. A claim without a valid ID cannot be recorded. LLM quotes must appear word for word in that evidence |
| Untrusted data | Instruction-like text is quarantined at load time and reported as witness tampering |
| Sensitive data | Secrets, tokens, emails, phone and card numbers are masked before any agent or LLM sees them |
| Honest uncertainty | Low scores, close rivals and missing sources lead to "inconclusive" with the missing items listed |
| Budget | At most 150 distinct tool calls and 5 steps per LLM agent. Tokens and time are recorded |
| Reproducible | Offline runs are deterministic. LLM runs use temperature 0 where the model allows it, and the trace is saved |
| Human gate | The package ends at `AWAITING_HUMAN_REVIEW`. Level 1 proposes no change |

## Known limits

- Tested on synthetic incidents only, and in offline mode.
- One onset is assumed per incident. Two unrelated faults at once are not separated.
- Lineage must be supplied.
- The replay stands in for a live platform.

## Level 2 plan

Add a remediation agent that proposes a minimal change marked "not applied", with risk, blast radius, validation and rollback. Add approve, reject and investigate-more buttons at the gate.
