# Usage declaration

Team **GenZCoders**, SHAASTRA 2027 Hackathon, Self-Healing Platform, Levels 1 and 2.

## AI used to build the project

We used Claude (Anthropic), through Claude Code, to help write the code, tests, synthetic incidents, documents and slides. Commits made with it carry a `Co-Authored-By` line.

## AI used when the project runs

| Mode | Model | What it does |
|---|---|---|
| Offline (default) | None | Playbooks and plain-code checks reach the verdict and rank the fixes |
| Live AI (optional) | Gemini 3.5 Flash-Lite, through the Gemini API free plan | Acts as Detective, Defender and Challenger, and writes the plain-language verdict |

The AI can request read-only tools and make arguments. It cannot set the confidence, rank or approve a fix, or change any system. Its claims count only with an exact quote from the evidence. The code also supports Groq, OpenAI and Anthropic, which we have not tested live.

## Recorded AI usage

| Run | Cases | Model calls | Input tokens | Output tokens |
|---|---|---|---|---|
| Final live scoring (`outputs/evaluation_llm.json`) | 29 | 219 | 346,386 | 12,959 |
| Sample traces (`outputs/live_ai/`) | 3 | 27 | 46,896 | 1,614 |

Earlier trial runs also used the Gemini API and are not in these totals. Each `trace.json` records the calls, tokens and time for its own case. Offline runs use no model and no tokens.

## Data

- All incidents, logs, metrics, names and companies are **synthetic**. We created them with AI assistance.
- No real company or personal data was used or sent to an AI provider.
- Secrets and personal details in a case are masked before any AI model sees them.

## Software and sources

- Python, with PyYAML, Requests, Streamlit, pandas and pytest.
- Slides: PptxGenJS and Microsoft PowerPoint.
- Research cited in the slides: Kim et al., "Why Do AI Agents Systematically Fail at Cloud Root Cause Analysis?", arXiv 2602.09937, 2026.

## Safety

DataCourt is read-only. It stops at the human approval gate and has no code that can apply a fix, even after approval.
