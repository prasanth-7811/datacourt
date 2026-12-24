# DataCourt

**Other agents guess the root cause. This one has to prove it.**

DataCourt takes one abnormal signal from a data platform and works out what went wrong, where and why. It is read-only. It puts each suspected cause on trial: a Detective argues for it, a Defender tries to clear it, and a Judge counts only claims backed by retrieved evidence. When the evidence is weak, the verdict is "inconclusive" and lists what is missing.

SHAASTRA 2027 Hackathon, Self-Healing Platform, **Level 1: detection and root cause diagnosis**.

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
python scripts/evaluate.py --seeds 20                # score against the answers
python scripts/blind_incidents.py                    # eight incidents written after the engine was frozen
python -m pytest -q
```

On Windows PowerShell, use `python -m datacourt.cli run (Get-ChildItem incidents)`.

Each run writes `outputs/<incident>/package.json` (machine-readable), `report.html` (for people) and `trace.json` (every tool call, loop and LLM claim).

## Turn on the LLM agents

Copy `.env.example` to `.env` and set `LLM_PROVIDER` (`gemini`, `groq`, `openai` or `anthropic`), `LLM_MODEL` and `LLM_API_KEY`. The Detective and Defender then choose their own tool calls, add suspects the rules missed and argue their case.

An LLM cannot set the confidence. Its claims count only if the quoted text really appears in the cited evidence. If the LLM fails, the case continues offline and the report says so.

Without a key, DataCourt runs offline using its playbooks and generic checks.

## Results

All incidents are **synthetic** and we wrote them ourselves. These are offline results, with no LLM.

| Test | DataCourt | Without the Defender | Blame the latest change |
|---|---|---|---|
| 13 scenarios × 21 variants (used while building) | 272 / 273 | 231 / 273 | 126 / 273 |
| 8 incidents written after the engine was frozen, first run | 7 / 8 | not run | 2 / 8 |

- "Blame the latest change" is judged only on naming the right component. The other two must also name the right failure class and change.
- The first row is not a fair estimate of real-world accuracy, because we fixed the engine using those scenarios. The second row is closer, but it is small.
- After the first run on the 8 incidents we fixed two faults found in the 13 scenarios. The score stayed 7 / 8.
- The miss on the 8 was a verdict of "inconclusive", not a wrong cause.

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

Add one YAML file to `playbooks/`. No code changes are needed, and a test proves it. See `docs/DESIGN.md`.

## Known limits

- The LLM agents have been tested only with a scripted stand-in, not scored on a live model.
- The live feed is a replay of a bundle. There is no connector to a real platform yet.
- Two harmless-looking events at the same time as the fault can lead to "inconclusive".
- A series needs at least 10 points, and the first half must be healthy.
- Offline mode recognises causes through playbook signals. New wording may fall to the "unknown" class.
- Masking covers common secret and personal-data formats, not every possible one.

## Acknowledgements

The code, incidents and slides were built with AI assistance from Claude. Libraries: PyYAML, Requests, Streamlit, pandas, pytest.
