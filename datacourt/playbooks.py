"""Playbooks are data. Drop a YAML file in playbooks/ to add a failure class."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent / "playbooks"


def load_playbooks(root=ROOT):
    books = {}
    for f in sorted(Path(root).glob("*.yaml")):
        p = yaml.safe_load(f.read_text(encoding="utf-8"))
        for key in ("id", "name", "steps"):
            if key not in p:
                raise ValueError(f"{f.name}: missing '{key}'")
        books[p["id"]] = p
    if "unknown" not in books:
        raise ValueError("a fallback playbook with id 'unknown' is required")
    return books


def _power_of_ten(r):
    return bool(r) and any(abs(r / k - 1) < 0.05 for k in (10, 100, 1000, 0.1, 0.01, 0.001))


def match(book, logs, shifts, runs, change):
    """Yield (weight, meaning, source, quote) for each signal seen. `source`
    names the tool whose evidence holds the quote."""
    sig = book.get("signals", {})
    for s in sig.get("logs", []):
        for e in logs:
            m = re.search(s["pattern"], e["message"], re.I)
            if m:
                yield s["weight"], s["meaning"], "logs", e["message"]
                break
    for s in sig.get("metrics", []):
        for e in shifts:
            if e.get("stable") or not re.search(s["name"], e["metric"], re.I):
                continue
            if s.get("direction") not in (None, e["direction"]):
                continue
            if s.get("power_of_ten") and not _power_of_ten(e["ratio"]):
                continue
            yield s["weight"], s["meaning"], "metrics", f"{e['metric']}: {e['before']} -> {e['after']}"
            break
    for s in sig.get("runs", []):
        for e in runs:
            if e["kind"] == s["kind"]:
                yield s["weight"], s["meaning"], "runs", f"{e['run_id']} {e['kind']}"
                break
    if change:
        body = "\n".join([change["type"], change["message"], *change["files"], change.get("diff", "")])
        for s in sig.get("changes", []):
            if "type" in s and change["type"] not in s["type"]:
                continue
            if re.search(s.get("pattern", "."), body, re.I):
                yield s["weight"], s["meaning"], "changes", f"{change['id']}: {change['message']}"
