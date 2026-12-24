"""Observe and detect: real incident or false alarm, alert grouping, severity,
first affected component. Plain code, so it is fast, free and repeatable."""
from .bundle import ts


def num(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def ancestors(edges, node):
    seen, todo = set(), [node]
    while todo:
        n = todo.pop()
        for up, down in edges:
            if down == n and up not in seen:
                seen.add(up)
                todo.append(up)
    return seen


def descendants(edges, node):
    return ancestors([(b, a) for a, b in edges], node)


def anomalies(tools, component):
    """All abnormal signals at one component, each with its evidence ID."""
    out = []
    eid, shifts = tools.call("detect_shifts", "police", component=component)
    out += [{"ts": s["onset"], "kind": "metric", "evidence": eid,
             "text": f"{s['metric']} moved {num(s['before'])} -> {num(s['after'])}", "raw": s} for s in shifts if "onset" in s]
    eid, logs = tools.call("new_log_events", "police", component=component)
    out += [{"ts": e["first_seen"], "kind": "log", "evidence": eid, "text": f"{e['level']}: {e['message']}", "raw": e}
            for e in logs]
    eid, runs = tools.call("get_runs", "police", component=component)
    out += [{"ts": a["ts"], "kind": "run", "evidence": eid, "text": f"run {a['run_id']} {a['kind']}", "raw": a}
            for a in runs["anomalies"]]
    return sorted(out, key=lambda a: a["ts"])


def triage(bundle, tools):
    lin_e, lin = tools.call("get_lineage", "police")
    edges = [tuple(e) for e in lin["edges"]]
    main = bundle.alerts[0]
    related, separate = [main["alert_id"]], []
    zone = ancestors(edges, main["component"]) | {main["component"]}
    zone |= set().union(*(descendants(edges, z) for z in zone))
    for a in bundle.alerts[1:]:
        near = abs((ts(a["fired_at"]) - ts(main["fired_at"])).total_seconds()) <= 7200
        (related if near and a["component"] in zone else separate).append(a["alert_id"])

    amap = {n["id"]: anomalies(tools, n["id"]) for n in lin["nodes"] if n["id"] in zone}
    amap = {c: a for c, a in amap.items() if a}
    cal_e, cal = tools.call("get_calendar", "police")

    false_alarm, why = False, ""
    hard = [a for v in amap.values() for a in v if a["kind"] != "metric"]
    shifts = [a for v in amap.values() for a in v if a["kind"] == "metric"]
    if not amap:
        false_alarm, why = True, "No metric, log or run is abnormal around this alert."
    elif not hard:
        def planned(a):
            for ev in cal:
                lo, hi = ev["expected_ratio"]
                r = a["raw"]["ratio"]
                if ev["start"] <= a["ts"] <= ev["end"] and r is not None and lo <= r <= hi:
                    return ev
        hits = [planned(a) for a in shifts]
        if all(hits):
            false_alarm = True
            why = f"Every shift fits the planned event '{hits[0]['name']}' and nothing failed ({cal_e})."

    first = min(amap, key=lambda c: amap[c][0]["ts"]) if amap else None
    spread = sorted(descendants(edges, first)) if first else []
    onset = amap[first][0]["ts"] if first else main["fired_at"]
    late = (ts(main["fired_at"]) - ts(onset)).total_seconds() / 60
    breach = main.get("sla_minutes") is not None and late > main["sla_minutes"]
    score = 2 * bool(main.get("business_critical")) + breach + (len(spread) >= 3)
    sev = "none" if false_alarm else ["SEV-4", "SEV-3", "SEV-2", "SEV-2", "SEV-1"][score]
    return {
        "real_incident": not false_alarm, "reason": why or "Abnormal signals that no planned event explains.",
        "severity": sev,
        "severity_basis": {"business_critical": bool(main.get("business_critical")), "sla_breached": breach,
                           "minutes_from_onset_to_alert": round(late), "downstream_components": len(spread)},
        "grouped_alerts": related, "separate_alerts": separate,
        "first_affected_component": first, "blast_radius": spread, "lineage_evidence": lin_e,
    }, amap, edges
