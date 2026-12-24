"""Command line: python -m datacourt.cli run|watch <incident folder>"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

from .bundle import load
from .llm import LLM, LLMError
from .pipeline import investigate
from .report import render
from .tools import shift

ROOT = Path(__file__).resolve().parent.parent


def load_env(path=ROOT / ".env"):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


def save(pkg, out):
    d = Path(out) / pkg["incident"]
    d.mkdir(parents=True, exist_ok=True)
    trace = {k: pkg[k] for k in ("incident", "trace", "loops", "llm_log", "usage", "warnings")}
    for name, text in (("package.json", json.dumps(pkg, indent=1, ensure_ascii=False)), ("report.html", render(pkg)),
                       ("trace.json", json.dumps(trace, indent=1, ensure_ascii=False))):
        (d / name).write_text(text, encoding="utf-8")
    return d


def summary(pkg):
    d = pkg["diagnosis"]
    if not d:
        return f"{pkg['incident']}: FALSE ALARM. {pkg['triage']['reason']}"
    s = f"{pkg['incident']}: {d['verdict']} ({d['confidence']:.0%}, {pkg['triage']['severity']})\n  what : {d['what']}\n  where: {d['where']}\n  when : {d['when']}\n  class: {d['failure_class_name']}"
    if d["inconclusive_reason"]:
        s += f"\n  note : {d['inconclusive_reason']}"
    return s


def replay(path):
    """Yield (time, new points, detections) as if the platform were live."""
    b, seen = load(path), set()
    times = sorted({p[0] for s in b.metrics.values() for p in s})
    for n, now in enumerate(times):
        found = []
        for key, pts in b.metrics.items():
            if key not in seen and shift([p for p in pts if p[0] <= now]):
                seen.add(key)
                found.append(key)
        yield now, {k: dict(p).get(now) for k, p in b.metrics.items()}, found


def main(argv=None):
    ap = argparse.ArgumentParser(prog="datacourt")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c, h in (("run", "investigate one or more bundles"), ("watch", "replay a bundle live, then investigate")):
        p = sub.add_parser(c, help=h)
        p.add_argument("bundles", nargs="+")
        p.add_argument("--out", default=str(ROOT / "outputs"))
        p.add_argument("--offline", action="store_true", help="do not use an LLM")
        p.add_argument("--speed", type=float, default=0.15, help="seconds per 10 min of data (watch)")
    a = ap.parse_args(argv)
    load_env()
    try:
        cfg = None if a.offline else LLM.from_env()
    except LLMError as e:
        sys.exit(f"LLM setup: {e}")
    for path in a.bundles:
        if a.cmd == "watch":
            for now, _, found in replay(path):
                print(f"{now}  " + ("DETECTED " + ", ".join(f"{c}.{m}" for c, m in found) if found else "ok"), flush=True)
                time.sleep(a.speed)
        llm = LLM(cfg.provider, cfg.model, cfg.key, cfg.base) if cfg else None  # fresh usage counters per incident
        pkg = investigate(path, llm)
        print(summary(pkg))
        for w in pkg["warnings"]:
            print("  warning:", w)
        print("  saved:", save(pkg, a.out) / "report.html")


if __name__ == "__main__":
    main()
