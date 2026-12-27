"""Score DataCourt with the live LLM from .env, one case at a time to respect
free-plan limits. A case counts as "full_llm" only if the LLM never dropped out.

  python scripts/score_llm.py --repeats 2 --save outputs/evaluation_llm.json
"""
import argparse
import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from datacourt.cli import load_env
from datacourt.llm import LLM
from datacourt.pipeline import investigate
from evaluate import right
from evaluate_fixes import BLIND, check
from make_incidents import World


def score(path, ans, cfg):
    pkg = investigate(path, LLM(cfg.provider, cfg.model, cfg.key, cfg.base))
    fix, _, safe = check(pkg, ans["scenario"], ans["change"])
    u, logs = pkg["usage"], pkg["llm_log"]
    row = {"case": Path(path).name, "diagnosis": bool(right(pkg, ans)), "fix": fix, "safe": safe, "mode": u["mode"],
           "calls": u["llm_calls"], "tokens_in": u["tokens_in"], "tokens_out": u["tokens_out"], "seconds": u["seconds"],
           "claims_accepted": sum(x["accepted"] for x in logs), "claims_rejected": sum(len(x["rejected"]) for x in logs)}
    print(row, pkg["warnings"], flush=True)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=1, help="rounds over the 8 later incidents")
    ap.add_argument("--save")
    ap.add_argument("--resume", action="store_true", help="keep cases in --save where the LLM never dropped out, right or wrong; rerun the rest")
    a = ap.parse_args()
    load_env()
    cfg = LLM.from_env() or sys.exit("No LLM configured")
    LLM.patience = 65  # free plans limit requests per minute
    old = json.loads(Path(a.save).read_text(encoding="utf-8")) if a.resume else {}
    if old and old["model"] != cfg.model:
        sys.exit("The saved results are from another model")
    done = {(g, r["case"]): r for g, x in old.get("groups", {}).items() for r in x["cases"] if r["mode"].startswith("llm")}
    out = {"provider": cfg.provider, "model": cfg.model, "groups": {}}
    with tempfile.TemporaryDirectory() as tmp:
        later = []
        for n, fn in enumerate(BLIND):
            w = World(random.Random(9000 + n))
            comp, classes, change = fn(w)
            w.write(Path(tmp) / fn.__name__)
            later.append((Path(tmp) / fn.__name__, {"component": comp, "classes": classes, "change": change, "scenario": fn.__name__}))
        practice = [(ROOT / "incidents" / f.stem, json.loads(f.read_text(encoding="utf-8"))) for f in sorted((ROOT / "answers").glob("*.json"))]
        for name, jobs in [(f"later_round_{i + 1}", later) for i in range(a.repeats)] + [("practice", practice)]:
            rows = [done.get((name, p.name)) or score(p, ans, cfg) for p, ans in jobs]
            out["groups"][name] = {"total": len(rows), **{k: sum(r[k] for r in rows) for k in ("diagnosis", "fix", "safe", "calls", "claims_accepted", "claims_rejected")},
                                   "full_llm": sum(r["mode"].startswith("llm") for r in rows), "cases": rows}
            print(name, {k: v for k, v in out["groups"][name].items() if k != "cases"}, flush=True)
            if a.save:
                Path(a.save).write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
