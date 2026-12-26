"""What each agent did during a case, step by step, in plain words.

Built only from the package's trace, evidence and verdict, so every step shown really happened.
"""
import re

from .report import METRIC, SEVERITY

AGENTS = {
    "detective": ("🕵️", "Detective", "collects evidence and names every possible cause"),
    "defender": ("🛡️", "Defender", "argues that each possible cause is innocent"),
    "judge": ("⚖️", "Judge", "weighs only the evidence and decides"),
    "planner": ("🧰", "Fix Planner", "drafts fixes, attacks each one and stops at the human gate"),
}


def _step(icon, title, detail="", evidence=None, tone="info"):
    return {"icon": icon, "title": title, "detail": detail, "evidence": evidence, "tone": tone}


def _label(metric):
    return METRIC.get(metric, metric.replace("_", " "))


def _num(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".") if isinstance(x, (int, float)) else str(x)


def plain(text):
    """'rows_out moved 897.58 -> 0' becomes 'rows produced dropped to zero (from 897.58)'."""
    def one(m):
        name, a, b = m.groups()
        try:
            x, y = float(a.replace(",", "")), float(b.replace(",", ""))
        except ValueError:
            return f"{_label(name)} changed from {a} to {b}"
        if y == 0:
            return f"{_label(name)} dropped to zero (from {a})"
        return f"{_label(name)} {'fell' if y < x else 'rose'} from {a} to {b}"
    return re.sub(r"(\S+) moved (\S+) -> (\S+?)(?=[\s;,]|$)", one, str(text))


def _component_check(comp, results):
    """One plain step per component, merging its measurement, log and run checks."""
    found, ev = [], None
    for tool, eid, res in results:
        if tool == "detect_shifts":
            for r in res or []:
                if not r.get("stable") and "onset" in r:
                    found.append(f"{_label(r['metric'])} {'fell' if r.get('direction') == 'down' else 'rose'} "
                                 f"from {_num(r['before'])} to {_num(r['after'])} at {str(r['onset'])[11:16]}")
                    ev = ev or eid
        elif tool == "new_log_events":
            for r in (res or [])[:2]:
                found.append(f"new {r.get('level', '').lower() or 'log'} message: “{r.get('message', '')}”")
                ev = ev or eid
        elif tool == "get_runs":
            for a in (res or {}).get("anomalies", []):
                found.append(f"a run {'got stuck' if a.get('kind') == 'stuck' else a.get('kind', 'went wrong')} ({a.get('run_id', '')})")
                ev = ev or eid
    if found:
        return _step("🔎", f"Checked {comp}: something changed", "; ".join(found), ev, "find")
    empty = all(not res or (isinstance(res, dict) and not res.get("runs") and not res.get("anomalies")) for _, _, res in results)
    if empty:
        return _step("⚪", f"Checked {comp}: no records to look at", "no measurements, messages or runs were available, so nothing could be checked",
                     results[0][1], "info")
    return _step("✅", f"Checked {comp}: looks normal", "measurements, messages and runs are as usual", results[0][1], "ok")


def steps(p):
    """Return {agent: [step, ...]} for the Detective, Defender and Judge."""
    ev, trace = p["evidence"], p["trace"]
    det, dfd, jdg = [], [], []

    by_comp, order = {}, []
    for t in trace:
        res = ev.get(t["evidence"], {}).get("result")
        tool, args = t["tool"], t["args"] or {}
        if t["actor"] == "police":
            if tool == "get_lineage":
                det.append(_step("🗺️", "Mapped how the data flows",
                                 f"{len(res.get('nodes', []))} parts of the system and {len(res.get('edges', []))} links between them", t["evidence"]))
            elif tool == "get_calendar":
                names = [c.get("name", "event") for c in res or []]
                det.append(_step("📅", "Checked the calendar for planned events",
                                 ("found: " + ", ".join(names)) if names else "no holidays, maintenance or launches planned", t["evidence"],
                                 "find" if names else "ok"))
            elif "component" in args:
                c = args["component"]
                if c not in by_comp:
                    by_comp[c] = []
                    order.append(c)
                by_comp[c].append((tool, t["evidence"], res))
        elif t["actor"] == "detective":
            if tool == "get_changes":
                where = args.get("component")
                items = res or []
                det.append(_step("🧾", f"Looked for recent changes{' to ' + where if where else ''}",
                                 (f"{len(items)} found: " + "; ".join(f"“{c.get('message', '')}”" for c in items[:3])) if items else "none found",
                                 t["evidence"], "find" if items else "ok"))
            elif tool == "search_past_incidents":
                det.append(_step("📚", "Searched past cases for a similar problem",
                                 f"{len(res or [])} similar case{'s' if len(res or []) != 1 else ''} found", t["evidence"], "find" if res else "ok"))
            else:
                det.append(_step("🔧", f"Used {tool.replace('_', ' ')}", "", t["evidence"]))
        elif t["actor"] == "defender":
            if tool == "coverage":
                miss = [k for k, v in (res or {}).items() if not v]
                dfd.append(_step("🗂️", f"Checked which records exist for {args.get('component', '?')}",
                                 ("missing: " + ", ".join(miss)) if miss else "logs, measurements and run history are all available",
                                 t["evidence"], "find" if miss else "ok"))
            else:
                dfd.append(_step("🔧", f"Used {tool.replace('_', ' ')}", "", t["evidence"]))

    # the evidence-gathering sweep belongs to the Detective, right after mapping the flow
    det[1:1] = [_component_check(c, by_comp[c]) for c in order]

    sus = p["suspects"]
    for s in sus:
        det.append(_step("🎯", f"Named a possible cause ({s['id']})", plain(s["statement"]), None, "find"))
    for s in sus:
        for c in s["claims"]:
            if c["stance"] == "for":
                det.append(_step("➕", f"Reason to blame {s['id']}", plain(c["text"]) + (f" — the record says “{c['quote']}”" if c.get("quote") else ""),
                                 c["evidence"], "find"))
    for s in sus:
        against = [c for c in s["claims"] if c["stance"] == "against"]
        if not against:
            dfd.append(_step("🤷", f"Could not defend {s['id']}", f"no innocent explanation found for: {plain(s['statement'])}", None, "find"))
        for c in against:
            dfd.append(_step("➖", f"Reason {s['id']} may be innocent", plain(c["text"]), c["evidence"], "ok"))

    d = p["diagnosis"]
    for lp in p["loops"]:
        n = lp.get("suspects", lp.get("new_claims", 0))
        what = (f"heard the case for and against {n} possible cause{'s' if n != 1 else ''}" if "suspects" in lp
                else f"tested the remaining causes against ones further upstream: {n} new argument{'s' if n != 1 else ''}")
        jdg.append(_step("🔁", f"Round {lp['round']}", what))
    if d:
        st = d["confidence_basis"]["settings"]
        jdg.append(_step("📏", "Applied the rules",
                         f"only reasons backed by real records count; a cause needs at least {st['convict']:.0%} confidence "
                         f"and must lead the next one by {st['margin']:.0%}; each missing piece of information lowers the ceiling"))
        names = {"convicted": "named as the cause", "cleared": "ruled out", "unproven": "not proven"}
        for s in sorted(sus, key=lambda s: -s["confidence"]):
            sc = s["score"]
            jdg.append(_step("⚖️", f"Weighed {s['id']}: {s['confidence']:.0%} → {names.get(s['status'], s['status'])}",
                             f"blame {sc['for']:g} · innocence {sc['against']:g} · missing info {sc['missing']:g} — {plain(s['statement'])}",
                             None, "find" if s["status"] == "convicted" else "ok" if s["status"] == "cleared" else "info"))
        if d["verdict"] == "ROOT_CAUSE_FOUND":
            jdg.append(_step("🏛️", "Verdict: cause found", f"{plain(d['what'])} ({d['confidence']:.0%} sure, "
                             f"{SEVERITY.get(p['triage']['severity'], (p['triage']['severity'],))[0].lower()} urgency)", None, "find"))
        else:
            jdg.append(_step("🏛️", "Verdict: not proven yet", d["inconclusive_reason"], None, "info"))
            for m in d["missing_evidence"]:
                jdg.append(_step("❓", "Needed to be sure", m))
    else:
        jdg.append(_step("🏛️", "Verdict: false alarm", p["triage"]["reason"], None, "ok"))

    r, fix = p["remediation"], []
    for o in sorted(r["options"], key=lambda o: o["id"]):
        fix.append(_step("📝", f"Drafted option {o['id']}: {o['title']}", o["why"]))
        for x in o["objections"]:
            fix.append(_step("🥊", f"Challenged {o['id']}", x["text"], x["evidence"], "find"))
    for o in r["options"]:
        best = o["id"] == r["recommended"]
        fix.append(_step("📏", f"Scored {o['id']}: {o['score']} of 100" + (" → recommended" if best else ""),
                         " · ".join(f"{k} {v:+d}" for k, v in o["score_parts"].items()), None, "ok" if best else "info"))
    if not r["options"]:
        fix.append(_step("💤", "No fix needed", r["note"], None, "ok"))
    for g in p["gate"]["decisions"]:
        fix.append(_step("🧑‍⚖️", f"{g['by']} chose to {g['action']} {g['option']}", g["reason"], None, "info"))
    fix.append(_step("🔐", "Stopped at the human gate", p["gate"]["note"]))

    if not dfd:
        dfd.append(_step("💤", "Nothing to defend", "there was no possible cause to argue about"))
    return {"detective": det, "defender": dfd, "judge": jdg, "planner": fix}


def summary(agent, s):
    """One line for when the agent is done."""
    n = len(s)
    if agent == "detective":
        k = sum(x["title"].startswith("Named") for x in s)
        return f"finished {n} steps and named {k} possible cause{'s' if k != 1 else ''}"
    if agent == "defender":
        k = sum(x["title"].startswith("Reason") for x in s)
        return f"finished {n} steps and raised {k} reason{'s' if k != 1 else ''} for innocence"
    if agent == "planner":
        k = sum(x["title"].startswith("Drafted") for x in s)
        return f"weighed {k} option{'s' if k != 1 else ''} and stopped for a person"
    verdict = next((x["title"] for x in s if x["title"].startswith("Verdict")), "done")
    return f"finished {n} steps · {verdict}"
