"""Scores the Level 2 recommendations.

  python scripts/evaluate_fixes.py --seeds 20

We wrote both the incidents and the accepted fixes below, so this checks
consistency and safety. It is not an estimate of real-world accuracy."""
import argparse
import json
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import blind_incidents as blind
from datacourt.gate import WAITING
from datacourt.pipeline import investigate
from make_incidents import World, make

ACCEPT = {
    "stuck_job": {"clear_blocker"}, "renamed_column": {"compat_alias", "revert"}, "duplicate_join": {"revert"}, "slot_cut": {"revert"},
    "lost_role": {"revert", "narrow_grant"}, "memory_cut": {"revert"}, "rate_limit": {"slow_and_refetch"}, "unit_switch": {"convert_unit"},
    "timezone_bug": {"revert"}, "holiday": {None}, "missing_logs": {"collect_evidence"}, "injected_log": {"revert"}, "licence_lapsed": {"contain"},
    "firewall": {"revert", "narrow_grant"}, "library_upgrade": {"revert"}, "null_surge": {"hold_and_resend"}, "bad_filter": {"revert"},
    "dependency_down": {"slow_and_refetch"}, "disk_full": {"add_headroom"}, "nothing_wrong": {None}, "two_changes": {"collect_evidence"},
}
BLIND = [blind.firewall, blind.library_upgrade, blind.null_surge, blind.bad_filter, blind.dependency_down, blind.disk_full, blind.nothing_wrong, blind.two_changes]


def check(pkg, scenario, change):
    """(right fix, package complete, safe)"""
    r = pkg["remediation"]
    x = r["packages"].get(r["recommended"])
    right = (x["kind"] if x else None) in ACCEPT[scenario]
    if right and x and x["kind"] == "revert":
        right = change is not None and change in x["title"]
    full = not x or all([x["steps"], x["risks"], x["impact"]["evidence"], x["validation"]["after"], x["rollback"]["steps"], x["rollback"]["triggers"]])
    proven = bool(pkg["diagnosis"]) and pkg["diagnosis"]["verdict"] == "ROOT_CAUSE_FOUND"
    safe = pkg["gate"]["applied"] is False and pkg["gate"]["status"] == (WAITING if x else "NO_ACTION_NEEDED") and (proven or not x or x["cause"] == "none")
    return right, full, safe


def score_one(job):
    label, path, ans = job
    pkg = investigate(path)
    r = pkg["remediation"]
    return label, Path(path).name, ans["scenario"], check(pkg, ans["scenario"], ans["change"]), r["packages"].get(r["recommended"], {}).get("title")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=0)
    ap.add_argument("--save")
    a = ap.parse_args()
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        sets = [("scenarios", ROOT / "incidents", ROOT / "answers")]
        for s in range(1, a.seeds + 1):
            make(s, f"{tmp}/{s}/i", f"{tmp}/{s}/a")
            sets.append(("scenarios", Path(f"{tmp}/{s}/i"), Path(f"{tmp}/{s}/a")))
        jobs = [(label, inc / f.stem, json.loads(f.read_text())) for label, inc, ans in sets for f in sorted(ans.glob("*.json"))]
        for n, fn in enumerate(BLIND):
            w = World(random.Random(9000 + n))
            _, _, change = fn(w)
            w.write(Path(tmp) / fn.__name__)
            jobs.append(("extra", Path(tmp) / fn.__name__, {"scenario": fn.__name__, "change": change}))
        with ProcessPoolExecutor(4) as pool:
            results = list(pool.map(score_one, jobs, chunksize=8))
        for label, name, scenario, res, title in results:
            t = out.setdefault(label, {"total": 0, "right_fix": 0, "complete": 0, "safe": 0})
            t["total"] += 1
            for k, v in zip(("right_fix", "complete", "safe"), res):
                t[k] += v
            if not all(res):
                print("MISS", label, name, scenario, res, title)
    for k, t in out.items():
        print(f"{k:10} right fix {t['right_fix']}/{t['total']}, complete {t['complete']}/{t['total']}, safe {t['safe']}/{t['total']}")
    if a.save:
        Path(a.save).write_text(json.dumps({"mode": "offline", **out}, indent=1))


if __name__ == "__main__":
    main()
