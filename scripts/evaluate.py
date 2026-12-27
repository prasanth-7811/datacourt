"""Scores DataCourt against the answers, next to two simpler methods.

  python scripts/evaluate.py             # 13 practice incidents
  python scripts/evaluate.py --seeds 20  # plus 20 re-generated variants of each
"""
import argparse
import json
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from datacourt.bundle import load
from datacourt.llm import LLM
from datacourt.pipeline import investigate
from make_incidents import make


def naive(path):
    """What a rushed engineer does: blame the latest change, else the alerting component."""
    b = load(path)
    ch = [c for c in b.changes if c["ts"] <= b.alerts[0]["fired_at"]]
    return ch[-1]["component"] if ch else b.alerts[0]["component"]


def right(pkg, ans):
    kind = ans["classes"][0]
    if kind == "false_alarm":
        return not pkg["triage"]["real_incident"]
    d = pkg["diagnosis"]
    if not d:
        return False
    if kind == "inconclusive":
        return d["verdict"] == "INCONCLUSIVE"
    change = next(s["change"] for s in pkg["suspects"] if s["id"] == d["suspect"])
    return d["verdict"] == "ROOT_CAUSE_FOUND" and d["where"] == ans["component"] and d["failure_class"] in ans["classes"] and change == ans["change"]


def score_set(job):
    """Score one set of incidents. Returns rows, in order."""
    label, inc, ansd, llm = job
    rows = []
    for f in sorted(Path(ansd).glob("*.json")):
        ans, p = json.loads(f.read_text()), Path(inc) / f.stem
        pkg = investigate(p, llm)
        ok, d = right(pkg, ans), pkg["diagnosis"] or {}
        miss = None if ok else (label, f.stem, ans["scenario"], d.get("verdict", "false alarm"), d.get("where"), d.get("failure_class"), d.get("confidence"))
        rows.append((ans["scenario"], ok, right(investigate(p, None, defender=False), ans), naive(p) == ans["component"], miss))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=0)
    ap.add_argument("--llm", action="store_true", help="use the LLM from .env (costs tokens)")
    ap.add_argument("--save", help="write results as JSON")
    a = ap.parse_args()
    llm = None
    if a.llm:
        from datacourt.cli import load_env
        load_env()
        llm = LLM.from_env() or sys.exit("No LLM configured")
        llm.patience = 65  # free plans limit requests per minute
    score, wrong = defaultdict(lambda: defaultdict(list)), []
    with tempfile.TemporaryDirectory() as tmp:
        sets = [("practice", ROOT / "incidents", ROOT / "answers")]
        for s in range(1, a.seeds + 1):
            make(s, f"{tmp}/{s}/i", f"{tmp}/{s}/a")
            sets.append((f"seed{s}", Path(f"{tmp}/{s}/i"), Path(f"{tmp}/{s}/a")))
        jobs = [(*s, llm) for s in sets]
        if llm:  # one at a time, to respect the provider's rate limit
            results = [score_set(j) for j in jobs]
        else:
            with ProcessPoolExecutor(4) as pool:
                results = list(pool.map(score_set, jobs))
        for k, ok, nodef, nv, miss in (row for rows in results for row in rows):
            score[k]["datacourt"].append(ok)
            score[k]["no_defender"].append(nodef)
            score[k]["naive"].append(nv)
            if miss:
                wrong.append(miss)
    cols = ["datacourt", "no_defender", "naive"]
    print(f"{'scenario':18}" + "".join(f"{c:>14}" for c in cols))
    tot = {c: [0, 0] for c in cols}
    for k, v in score.items():
        print(f"{k:18}" + "".join(f"{sum(v[c]):>10}/{len(v[c])}" for c in cols))
        for c in cols:
            tot[c][0] += sum(v[c])
            tot[c][1] += len(v[c])
    print(f"{'TOTAL':18}" + "".join(f"{tot[c][0]:>10}/{tot[c][1]}" for c in cols))
    print("naive is judged only on naming the right component; the others also need the right class and change.")
    for w in wrong:
        print("MISS", *w)
    if a.save:
        Path(a.save).write_text(json.dumps({"mode": "llm" if llm else "offline", "variants_per_scenario": a.seeds + 1, "total": tot,
                                            "per_scenario": {k: {c: [sum(v[c]), len(v[c])] for c in cols} for k, v in score.items()}}, indent=1))


if __name__ == "__main__":
    main()
