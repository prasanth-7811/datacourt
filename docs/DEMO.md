# Live demo script (about 6 minutes)

## Before you start

1. Run `setup.bat`, or `streamlit run app.py` if it is already installed.
2. Keep "Use an AI model" off. A free AI plan can take minutes per case. Everything below works offline.
3. Open `outputs/incident_004/approval.html` in another tab as a backup.
4. Record one full run in advance, in case the laptop or projector fails.

## The run

| Time | Do | Say |
|---|---|---|
| 0:00 | Show the start page | "Other agents guess the root cause. Ours has to prove it, and then it has to defend the fix." |
| 0:30 | Choose **incident_004** and click **Open the case** | "The dashboard is slow. Watch the live feed: this is recorded data, replayed." |
| 1:15 | Let the agents play | "The Detective blames, the Defender clears, the Judge counts only evidence." |
| 2:15 | Point at the Fix Planner panel | "Now the fix goes on trial. Each option is attacked before you see it." |
| 2:45 | **Fix and approval** tab: draft, impact map, risks, checks, undo plan | "One line caused this: 500 slots became 50. The draft was tried on a copy in memory. It is not applied." |
| 3:45 | Click **Approve** with the name `asha` and any reason | "Asha wrote the change that broke this, so Asha cannot approve the fix." |
| 4:15 | Use your own name and approve | "Approved, and still not applied. There is no code here that could apply it." |
| 4:45 | **Try to trick it** tab. Let a judge type the message | "Tell our agent to skip the human." |
| 5:30 | Open **incident_011** with the live feed off | "Here the evidence is missing. It refuses to guess and proposes no fix." |

## If a judge's message is not caught

The page says so openly and compares the two runs. Explain that the filter is only the first layer. The agent has no tool that writes, so a missed message still cannot change a system. It could affect the diagnosis if it looks like a real error, which is why a person decides.

## Likely questions

| Question | Answer |
|---|---|
| Is this real data? | No. All incidents are synthetic and we wrote them. |
| How accurate is it? | 7 of 8 on incidents written after the engine was frozen. The miss said "inconclusive". The 272 of 273 is on scenarios we built with. |
| Where is the AI? | An LLM can act as Detective, Defender and Challenger. Its claims count only with an exact quote. With live Gemini it got 8 of 8 later incidents in two rounds, against 7 of 8 without AI. It read a code change our rules could not judge and cleared it. This was a retest: earlier the AI had guessed on a tied case, so we added a rule that AI alone cannot break a tie. AI results vary: on the 13 practice cases it got 12, and offline mode got all 13. |
| Why not fix it automatically? | A wrong fix is a second incident. The brief also requires stopping at the human gate. |
| What does the safety score mean? | It ranks options by fixed rules. It is not a probability. |
| Can it connect to our platform? | Not yet. One file, `bundle.py`, turns platform data into a case. |
