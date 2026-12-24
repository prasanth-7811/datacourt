"""The adapter. This is the ONLY file that knows the on-disk incident format.
To use another platform or the organisers' format, produce a Bundle here and
leave the agents untouched."""
import csv
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .guard import clean


def ts(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00")).replace(tzinfo=None)


@dataclass
class Bundle:
    name: str
    alerts: list
    logs: list
    metrics: dict          # (component, metric) -> [(iso_ts, value)]
    runs: list
    nodes: list
    edges: list
    changes: list
    calendar: list
    past: list
    configs: dict
    files: dict
    masked: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)

    @property
    def window(self):
        t = [p[0] for s in self.metrics.values() for p in s] + [l["ts"] for l in self.logs]
        t = t or [a["fired_at"] for a in self.alerts]
        return min(t), max(t)


def load(path):
    root = Path(path)
    if not (root / "alerts.json").exists():
        raise FileNotFoundError(f"{root} is not an incident bundle: alerts.json is missing")
    counter, flags = {}, []

    def js(name, default):
        p = root / name
        if not p.exists():
            return default
        return clean(json.loads(p.read_text(encoding="utf-8")), name, counter, flags)

    logs = []
    p = root / "logs.jsonl"
    if p.exists():
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                logs.append(clean(json.loads(line), f"logs.jsonl:{i}", counter, flags))
    metrics = {}
    p = root / "metrics.csv"
    if p.exists():
        with p.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                metrics.setdefault((r["component"], r["metric"]), []).append((r["ts"], float(r["value"])))
    for s in metrics.values():
        s.sort()

    def tree(sub):
        d = root / sub
        out = {}
        if d.exists():
            for f in sorted(d.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(root).as_posix()
                    out[rel] = clean(f.read_text(encoding="utf-8", errors="replace"), rel, counter, flags)
        return out

    lin = js("lineage.json", {"nodes": [], "edges": []})
    return Bundle(root.name, js("alerts.json", []), sorted(logs, key=lambda r: r["ts"]), metrics,
                  js("runs.json", []), lin["nodes"], [tuple(e) for e in lin["edges"]],
                  js("changes.json", []), js("calendar.json", []), js("past_incidents.json", []),
                  tree("config"), tree("repo"), counter, flags)
