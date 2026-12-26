"""Runs one case end to end and returns the diagnosis package (a dict)."""
import time

from . import __version__
from .agents import narrate, review_fixes, run_agent
from .bundle import load
from .court import SCORE, Case
from .gate import open_gate
from .llm import LLMError
from .playbooks import load_playbooks
from .remedy import propose
from .tools import Tools
from .triage import ancestors, triage


def _chain(case, top):
    """Shortest lineage path from the culprit to the alerting component."""
    start, goal, paths = top["component"], case.alert["component"], [[top["component"]]]
    seen = {start}
    while paths:
        p = paths.pop(0)
        if p[-1] == goal:
            return [{"component": c, "first_anomaly": case.amap[c][0]["ts"] if c in case.amap else None,
                     "signal": case.amap[c][0]["text"] if c in case.amap else ("trigger, no abnormal signal of its own" if c == start else "no abnormal signal recorded"),
                     "evidence": case.amap[c][0]["evidence"] if c in case.amap else case.tri["lineage_evidence"]} for c in p]
        for up, down in case.edges:
            if up == p[-1] and down not in seen:
                seen.add(down)
                paths.append(p + [down])
    return []


def _timeline(case):
    rows = [{"ts": c["ts"], "component": c["component"], "event": f"{c['type']} change {c['id']}: {c['message']}"} for c in case.b.changes]
    rows += [{"ts": a["ts"], "component": c, "event": a["text"], "evidence": a["evidence"]} for c, v in case.amap.items() for a in v[:3]]
    rows += [{"ts": a["fired_at"], "component": a["component"], "event": f"ALERT {a['title']}"} for a in case.b.alerts]
    return sorted(rows, key=lambda r: r["ts"])


def investigate(path, llm=None, defender=True, playbooks=None):
    t0 = time.time()
    b, books = load(path), playbooks or load_playbooks()
    tools = Tools(b)
    tri, amap, edges = triage(b, tools)
    pkg = {
        "schema": "datacourt/level2", "version": __version__, "incident": b.name, "alert": b.alerts[0], "triage": tri,
        "diagnosis": None, "suspects": [], "causal_chain": [], "timeline": [], "loops": [], "llm_log": [],
        "security": {"injection_attempts": b.flags, "masked_values": b.masked, "blocked_tool_calls": tools.blocked},
    }
    warn = []
    case = Case(b, tools, books, tri, amap, edges)
    if tri["real_incident"]:
        dropped = case.detect_suspects()
        if dropped:
            pkg["loops"].append({"round": 0, "reason": "short list full", "not_investigated": dropped})
        for s in case.suspects:
            case.prosecute(s)

        def agent(role):
            nonlocal llm
            if llm:
                try:
                    pkg["llm_log"].append(run_agent(role, case, llm))
                except LLMError as e:
                    warn.append(f"{role}: {e}. Continued offline.")
                    llm = None
        used = llm
        agent("detective")
        for s in case.suspects:
            if s["raised_by"] != "detective" or not s["claims"]:
                case.prosecute(s)
        case.loops.append({"round": 1, "reason": "prosecute and defend every suspect", "suspects": len(case.suspects)})
        if defender:
            for s in list(case.suspects):
                case.defend(s)
            agent("defender")
            case.cross_examine()
        for s in case.suspects:
            case.find_gaps(s)
        top, why = case.judge()
        say = None
        if top and not why and llm:
            try:
                say = narrate(case, top, llm)
            except LLMError as e:
                warn.append(f"clerk: {e}. Used the template summary.")
        support = [c for c in top["claims"] if c["stance"] == "for"] if top else []
        first = tri["first_affected_component"]
        pkg["diagnosis"] = {
            "verdict": "INCONCLUSIVE" if why else "ROOT_CAUSE_FOUND",
            "inconclusive_reason": why,
            "what": say["what"] if say else (top["statement"] if top else "unknown"),
            "where": top["component"] if top else first,
            "when": top["trigger_ts"] if top else None,
            "why": say["why"] if say else "; ".join(f"{c['text']} [{c['evidence']}]" for c in support),
            "symptom": say["symptom"] if say else f"{b.alerts[0]['title']} at {b.alerts[0]['component']}",
            "failure_class": top["class"] if top else "unknown",
            "failure_class_name": books[top["class"]]["name"] if top else "Unknown",
            "suspect": top["id"] if top else None,
            "confidence": top["confidence"] if top else 0.0,
            "confidence_basis": {**top["score"], "formula": "for / (for + k + 2*against), capped at 0.95 - 0.12*missing", "settings": SCORE} if top else {},
            "missing_evidence": top["missing"] if top else [],
            "evidence": sorted({c["evidence"] for c in support}, key=lambda e: int(e[1:])),
        }
        pkg["suspects"] = sorted(case.suspects, key=lambda s: -s["confidence"])
        pkg["causal_chain"] = _chain(case, top) if top and not why else []
        pkg["loops"] += case.loops

        def review(options):
            nonlocal llm
            if llm:
                try:
                    pkg["llm_log"].append(review_fixes(case, options, llm))
                except LLMError as e:
                    warn.append(f"challenger: {e}. Continued offline.")
                    llm = None
        pkg["remediation"] = propose(case, pkg, review)
        if used and not llm:
            used_mode = "offline after LLM error"
        else:
            used_mode = "llm" if used else "offline"
        m = used
    else:
        pkg["remediation"] = propose(case, pkg)
        used_mode, m = ("llm available, not needed" if llm else "offline"), llm
    pkg["timeline"] = _timeline(case)
    pkg["evidence"] = tools.ledger
    pkg["trace"] = tools.trace
    pkg["gate"] = open_gate(pkg)
    pkg["warnings"] = warn
    pkg["usage"] = {"mode": used_mode, "provider": m.provider if m else None, "model": m.model if m else None,
                    "llm_calls": m.calls if m else 0, "tokens_in": m.tokens_in if m else 0, "tokens_out": m.tokens_out if m else 0,
                    "tool_calls": len(tools.ledger), "seconds": round(time.time() - t0, 2)}
    return pkg
