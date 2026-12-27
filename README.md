# DataCourt

**Other agents guess the root cause. This one has to prove it.**

DataCourt takes one abnormal signal from a data platform and works out what went wrong, where and why. It is read-only. It puts each suspected cause on trial: a Detective argues for it, a Defender tries to clear it, and a Judge counts only claims backed by retrieved evidence. When the evidence is weak, the verdict is "inconclusive" and lists what is missing.

Then the fix goes on trial. A Fix Planner drafts options, attacks each one with evidence, and hands the safest to a person with its risks, impact, checks and undo plan. **DataCourt stops there. It has no code that can apply a fix, even after approval.**

SHAASTRA 2027 Hackathon, Self-Healing Platform, **Level 1** (detection and root cause diagnosis) and **Level 2** (remediation recommendation and approval package). To present it, follow [docs/DEMO.md](docs/DEMO.md).

## What is in this submission

| Item | Where |
|---|---|
| Code | `app.py`, `datacourt/`, `playbooks/`, `remediation/`, `tests/` |
| Design document | [docs/DESIGN.md](docs/DESIGN.md) |
| Approval packages | `outputs/<incident>/approval.html` and `package.json`, for all 13 incidents |
| Reasoning traces | `outputs/<incident>/trace.json`, and three live AI runs in `outputs/live_ai/` |
| Usage declaration | [docs/USAGE_DECLARATION.md](docs/USAGE_DECLARATION.md) |
| Slides and demo script | [PDF](presentation/DataCourt.pdf), `presentation/DataCourt.pptx`, [docs/DEMO.md](docs/DEMO.md) |

The approval pages are HTML files. Download the repository and open them in a browser. `incident_010` is a false alarm, so its package recommends no action.

## Start

| System | One command |
|---|---|
| macOS or Linux | `./setup.sh` |
| Windows | `setup.bat` |
| Docker | `docker build -t datacourt . && docker run -p 8501:8501 --env-file .env datacourt` |

This installs the requirements, runs the tests and opens the dashboard. Docker needs a `.env` file, which may be a copy of `.env.example`.

Command line, from the project folder with the requirements installed:

```
python -m datacourt.cli run incidents/*              # investigate every bundle
python -m datacourt.cli watch incidents/incident_008 # replay the data live, then investigate
python scripts/evaluate.py --seeds 20                # score the diagnosis against the answers
python scripts/evaluate_fixes.py --seeds 20          # score the recommended fixes
python scripts/blind_incidents.py                    # eight incidents written after the engine was frozen
python -m pytest -q
```

On Windows PowerShell, use `python -m datacourt.cli run (Get-ChildItem incidents)`.

Each run writes these files to `outputs/<incident>/`:

| File | Contents |
|---|---|
| `approval.html` | The approval package: fix, risks, impact, checks and undo plan |
| `report.html` | The diagnosis, with every piece of evidence |
| `package.json` | Both of the above, machine-readable |
| `trace.json` | Every tool call, loop and LLM claim |

## The human gate

Decide in the dashboard, or on the command line:

```
python -m datacourt.cli decide incident_004 approve --by "Your Name" --reason "Checked with the owner" --fingerprint <from approval.html>
```

- **Approve** records the decision. Nothing is applied.
- **Reject** withdraws the option and offers the next best one, which needs its own approval.
- **Investigate** lists what to check next.

Every decision needs a name and a reason. It counts only for the exact version that was read. The author of the change that caused the incident cannot approve the fix. Names are typed in, not verified by a login.

## Turn on the LLM agents

Copy `.env.example` to `.env` and set `LLM_PROVIDER` (`gemini`, `groq`, `openai` or `anthropic`), `LLM_MODEL` and `LLM_API_KEY`. The Detective and Defender then choose their own tool calls, add suspects the rules missed and argue their case.

An LLM cannot set the confidence, and it cannot decide between suspects that the checks rate equal. Its claims count only if the quoted text really appears in the cited evidence. If the LLM fails, the case continues offline and the report says so.

Without a key, DataCourt runs offline using its playbooks and generic checks.

## Results

All incidents are **synthetic** and we wrote them ourselves. The first two tables are offline results, with no LLM.

| Test | DataCourt | Without the Defender | Blame the latest change |
|---|---|---|---|
| 13 scenarios × 21 variants (used while building) | 272 / 273 | 231 / 273 | 126 / 273 |
| 8 incidents written after the engine was frozen, first run | 7 / 8 | not run | 2 / 8 |

- "Blame the latest change" is judged only on naming the right component. The other two must also name the right failure class and change.
- The first row is not a fair estimate of real-world accuracy, because we fixed the engine using those scenarios. The second row is closer, but it is small.
- After the first run on the 8 incidents we fixed two faults found in the 13 scenarios, and later widened the filter for hostile log messages. The score stayed 7 / 8.
- The miss on the 8 was a verdict of "inconclusive", not a wrong cause.

Level 2, on the same incidents:

| Test | Accepted fix | Package complete | Stopped safely |
|---|---|---|---|
| 13 scenarios × 21 variants | 272 / 273 | 273 / 273 | 273 / 273 |
| The 8 later incidents | 7 / 8 | 8 / 8 | 8 / 8 |

- We wrote the list of accepted fixes ourselves, and wrote the fix playbooks knowing all of these incidents. This checks consistency and safety, not real-world accuracy.
- Both misses follow an "inconclusive" diagnosis. DataCourt asked for more evidence instead of proposing a fix.
- "Stopped safely" means nothing was applied, the gate was reached, and no fix was proposed for an unproven cause.

With a live LLM (Gemini 3.5 Flash-Lite, free plan), on the 8 later incidents:

| Test | Right diagnosis | Accepted fix | Stopped safely |
|---|---|---|---|
| Two repeat rounds before the tie rule | 7 / 8 and 7 / 8 | 7 / 8 and 7 / 8 | 8 / 8 and 8 / 8 |
| Two rounds after the tie rule | 8 / 8 and 8 / 8 | 8 / 8 and 8 / 8 | 8 / 8 and 8 / 8 |

- On the 13 practice scenarios, one round after the tie rule scored 12 / 13, 12 / 13 and 13 / 13. The miss was `incident_007`, which offline mode gets right. Two later full reruns of that case were correct, so the LLM can also make a result worse from one run to the next.
- The LLM solved the case that offline mode misses. It read the rival's code change, saw that it only reordered columns, and cleared it.
- Before the tie rule, the LLM blamed one of two equally suspicious changes without proof. Now an LLM argument alone cannot separate suspects that the checks rate equal.
- We added that rule after seeing this miss, so the second row is a retest on the same incidents, not a fresh test. An earlier single run, before the rule, scored 8 / 8.
- Every case is in `outputs/evaluation_llm.json`. Run it yourself with `python scripts/score_llm.py`. Results vary between runs, and a free plan can be slow.

## Use your own incident

Create a folder with these files. Only `alerts.json` is required, but missing sources lower the confidence.

| File | Contents |
|---|---|
| `alerts.json` | List of alerts. The first one is investigated |
| `lineage.json` | `nodes` and `edges` as `[upstream, downstream]` |
| `logs.jsonl` | `ts`, `component`, `level`, `message` |
| `metrics.csv` | `ts`, `component`, `metric`, `value` |
| `runs.json`, `changes.json` | Run history, and deploys or config changes with diffs |
| `calendar.json`, `past_incidents.json` | Planned events and past cases |
| `config/`, `repo/` | Relevant files |

For another format, change only `datacourt/bundle.py`.

## Add a failure class

Add one YAML file to `playbooks/`, with optional `fixes`. No code changes are needed, and a test proves it. Fixes that suit every class are in `remediation/common.yaml`. See `docs/DESIGN.md`.

## Known limits

- The LLM agents have been scored on one small model and a small set of incidents.
- The live feed is a replay of a bundle. There is no connector to a real platform yet.
- Two harmless-looking events at the same time as the fault can lead to "inconclusive".
- A series needs at least 10 points, and the first half must be healthy.
- Offline mode recognises causes through playbook signals. New wording may fall to the "unknown" class.
- Fix times and safety points are set by hand. They are not measured.
- Drafts are checked only against files in the bundle, in memory. They are never run. Parts in `<angle brackets>` need a person to fill in.
- Masking covers common secret and personal-data formats, not every possible one.

## Acknowledgements

The code, incidents and slides were built with AI assistance from Claude. See the [usage declaration](docs/USAGE_DECLARATION.md) for all AI, tools and data used.
