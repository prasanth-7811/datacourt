"""Read-only investigation tools. Every call is stored in an evidence ledger
and gets an ID (E1, E2, ...). A claim without a ledger ID is not evidence.
There is no tool that writes; a request for any other name is blocked and logged."""
import json
import re
from datetime import timedelta
from statistics import median

from .bundle import ts
from .guard import QUARANTINED

ALLOWED = {
    "get_lineage": "Dependency graph. args: none",
    "detect_shifts": "Metric series that changed level. args: component",
    "get_metric": "Raw recent points of one metric. args: component, metric",
    "new_log_events": "WARN/ERROR messages that did not occur in the healthy baseline. args: component",
    "search_logs": "Case-insensitive text search in logs. args: text, component (optional)",
    "get_runs": "Run history plus run anomalies. args: component",
    "get_changes": "Deploys, config, schema, IAM and infra changes. args: component (optional)",
    "read_file": "Read a repo or config file. args: path",
    "list_files": "List repo and config files. args: none",
    "get_calendar": "Planned business events. args: none",
    "search_past_incidents": "Similar past incidents. args: text",
    "coverage": "Which evidence sources exist for a component. args: component",
}


class Blocked(Exception):
    pass


def template(msg):
    msg = re.sub(r"'[^']*'|\"[^\"]*\"|`[^`]*`", "<v>", msg)
    return re.sub(r"\b[0-9a-f]{8,}\b|\d+(\.\d+)?", "#", msg)


def shift(points):
    """First sustained level change against the first half of the series."""
    n = len(points)
    if n < 10:
        return None
    v = [p[1] for p in points]
    base = v[: n // 2]
    med = median(base)
    mad = 1.4826 * median(abs(x - med) for x in base)
    tol = max(5 * mad, 0.25 * abs(med)) or 2 * max(abs(x) for x in base)  # flat-zero series: any sustained rise counts
    for i in range(n // 2, n - 1):
        a, b = v[i] - med, v[i + 1] - med
        if abs(a) > tol and abs(b) > tol and a * b > 0:
            after = median(v[i:])
            return {"onset": points[i][0], "before": round(med, 4), "after": round(after, 4),
                    "ratio": round(after / med, 4) if med else None,
                    "direction": "up" if a > 0 else "down"}
    return None


class Tools:
    def __init__(self, bundle, max_calls=150):
        self.b, self.max_calls = bundle, max_calls
        self.ledger, self.trace, self.blocked, self._cache = {}, [], [], {}

    def call(self, name, actor="system", **args):
        if name not in ALLOWED:
            self.blocked.append({"actor": actor, "tool": name, "args": args})
            self.trace.append({"step": len(self.trace) + 1, "actor": actor, "tool": name, "blocked": True})
            raise Blocked(f"'{name}' is not a read-only tool; call blocked")
        key = name + json.dumps(args, sort_keys=True)
        if key in self._cache:
            return self._cache[key], self.ledger[self._cache[key]]["result"]
        if len(self.ledger) >= self.max_calls:
            raise Blocked("tool-call budget used up")
        result = getattr(self, "_" + name)(**args)
        eid = f"E{len(self.ledger) + 1}"
        self.ledger[eid] = {"id": eid, "tool": name, "args": args, "result": result}
        self._cache[key] = eid
        self.trace.append({"step": len(self.trace) + 1, "actor": actor, "tool": name, "args": args, "evidence": eid})
        return eid, result

    # ---- tools ----
    def _mid(self):
        lo, hi = map(ts, self.b.window)
        return lo + (hi - lo) / 2

    def _get_lineage(self):
        return {"nodes": self.b.nodes, "edges": [list(e) for e in self.b.edges]}

    def _detect_shifts(self, component):
        out = []
        for (c, m), pts in sorted(self.b.metrics.items()):
            if c == component:
                s = shift(pts)
                out.append({"metric": m, **(s or {"stable": True, "median": round(median(p[1] for p in pts), 4)})})
        return out

    def _get_metric(self, component, metric):
        return self.b.metrics.get((component, metric), [])[-24:]

    def _new_log_events(self, component):
        mid, old, new = self._mid(), set(), {}
        for r in self.b.logs:
            if r["component"] != component or r["level"] not in ("WARN", "ERROR", "FATAL") \
                    or r["message"] == QUARANTINED:
                continue
            t = template(r["message"])
            if ts(r["ts"]) < mid:
                old.add(t)
            elif t not in old:
                new.setdefault(t, {"first_seen": r["ts"], "level": r["level"], "message": r["message"], "count": 0})["count"] += 1
        return list(new.values())

    def _search_logs(self, text, component=None):
        hits = [r for r in self.b.logs if text.lower() in r["message"].lower() and component in (None, r["component"])]
        return {"total": len(hits), "first": hits[:8]}

    def _get_runs(self, component):
        runs = sorted((r for r in self.b.runs if r["component"] == component), key=lambda r: r["start"])
        now, ok = ts(self.b.window[1]), [r for r in runs if r["status"] == "success"]
        dur = median(r["duration_s"] for r in ok) if ok else None
        anomalies = []
        for r in runs:
            if r["status"] == "failed":
                anomalies.append({"kind": "failed", "ts": r["end"] or r["start"], "run_id": r["run_id"]})
            elif r["status"] == "running" and dur and (now - ts(r["start"])).total_seconds() > 3 * dur:
                anomalies.append({"kind": "stuck", "ts": (ts(r["start"]) + timedelta(seconds=2 * dur)).isoformat(),
                                  "run_id": r["run_id"], "normal_duration_s": dur})
        return {"anomalies": anomalies, "runs": runs[-10:]}

    def _get_changes(self, component=None):
        return [c for c in self.b.changes if component in (None, c["component"])]

    def _list_files(self):
        return sorted([*self.b.files, *self.b.configs])

    def _read_file(self, path):
        text = self.b.files.get(path, self.b.configs.get(path))
        return {"path": path, "content": text[:6000]} if text is not None else {"path": path, "error": "not found"}

    def _get_calendar(self):
        return self.b.calendar

    def _search_past_incidents(self, text):
        words = set(re.findall(r"[a-z]{4,}", text.lower()))
        scored = [(len(words & set(re.findall(r"[a-z]{4,}", json.dumps(p).lower()))), i, p) for i, p in enumerate(self.b.past)]
        return [p for s, _, p in sorted(scored, key=lambda x: (-x[0], x[1])) if s >= 2][:3]

    def _coverage(self, component):
        return {"logs": any(r["component"] == component for r in self.b.logs),
                "metrics": any(c == component for c, _ in self.b.metrics),
                "runs": any(r["component"] == component for r in self.b.runs)}
