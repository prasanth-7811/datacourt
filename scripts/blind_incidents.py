"""Eight extra SYNTHETIC incidents, written after the engine was frozen and
scored once. They measure how the offline engine copes with new situations.

  python scripts/blind_incidents.py
"""
import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from datacourt.pipeline import investigate
from evaluate import naive, right
from make_incidents import World


def firewall(w):
    cid = w.change(w.k - 0.4, w.ing, "network", "Tighten egress rules", ["net/egress.tf"], "-  allow 10.20.0.0/16 tcp 5432\n+  deny 10.20.0.0/16")
    w.fail(w.ing)
    w.log(w.k + 0.2, w.ing, "ERROR", "could not open socket to 10.20.4.8:5432, no route")
    w.set(w.ing, "row_count", 0)
    w.set(w.stg, "row_count", 0, w.k + 1)
    w.alert("No new rows since morning", w.stg)
    return w.ing, ["auth_connectivity"], cid


def library_upgrade(w):
    cid = w.change(w.k - 0.5, w.stg, "code", "Bump parser library", ["requirements.lock"], "-fastparse==1.8.2\n+fastparse==2.0.0")
    w.fail(w.stg)
    w.log(w.k + 0.2, w.stg, "ERROR", "Traceback: AttributeError: module fastparse has no attribute read_all")
    w.set(w.stg, "row_count", 0)
    w.set(w.mart, "rows_out", 0, w.k + 1)
    w.cosmetic(gap=0.2)
    w.alert("Model did not build", w.mart)
    return w.stg, ["code_defect"], cid


def null_surge(w):
    w.series(w.src, "null_pct[customer_id]", 0.4)
    w.set(w.src, "null_pct[customer_id]", 37)
    w.scale(w.mart, "rows_out", 0.62, w.k + 1)
    w.scale(w.mart, "revenue", 0.62, w.k + 1)
    w.change(w.k - 5, w.mart, "code", "Reorder select list", [f"models/{w.mart}.sql"], "-select a, b\n+select b, a")
    w.alert("Revenue is lower than expected", w.dash)
    return w.src, ["data_quality"], None


def bad_filter(w):
    cid = w.change(w.k - 0.3, w.stg, "code", "Exclude test accounts", [f"models/{w.stg}.sql"], "+where account_type != 'test'")
    w.scale(w.stg, "row_count", 0.55)
    w.scale(w.mart, "rows_out", 0.55, w.k + 1)
    w.scale(w.mart, "revenue", 0.55, w.k + 1)
    w.log(w.k + 1, w.ing, "WARN", "disk usage at 71 percent")
    w.alert("Customer count fell", w.side)
    return w.stg, ["sql_transformation"], cid


def dependency_down(w):
    w.series(w.src, "http_5xx_rate", 0, 0)
    w.set(w.src, "http_5xx_rate", 0.9)
    w.fail(w.ing)
    w.log(w.k + 0.2, w.ing, "ERROR", "503 from upstream service, retries exhausted")
    w.set(w.ing, "row_count", 0)
    w.set(w.stg, "row_count", 0, w.k + 1)
    w.cosmetic()
    w.alert("Table is not updating", w.stg)
    return w.src, ["api_dependency"], None


def disk_full(w):
    w.series(w.stg, "disk_used_pct", 60)
    w.set(w.stg, "disk_used_pct", 99)
    w.fail(w.stg)
    w.log(w.k + 0.2, w.stg, "ERROR", "write failed: No space left on device")
    w.set(w.mart, "rows_out", 0, w.k + 1)
    w.change(w.k - 6, w.ing, "config", "Raise retry count", ["deploy/ingest.yaml"], "-  retries: 2\n+  retries: 3")
    w.alert("Transform job failed", w.stg)
    return w.stg, ["infra_config"], None


def nothing_wrong(w):
    w.cosmetic()
    w.alert("Freshness check flapped", w.dash)
    return None, ["false_alarm"], None


def two_changes(w):
    """Two plausible changes at one component at the same moment, no distinguishing evidence."""
    w.change(w.k - 0.4, w.mart, "code", "Tune model A", [f"models/{w.mart}.sql"], "-where status = 1\n+where status in (1)")
    w.change(w.k - 0.3, w.mart, "code", "Tune model B", [f"models/{w.mart}.sql"], "-where region = 2\n+where region in (2)")
    w.scale(w.mart, "revenue", 0.5)
    w.alert("Revenue halved", w.dash)
    return None, ["inconclusive"], None


if __name__ == "__main__":
    tot = [0, 0]
    with tempfile.TemporaryDirectory() as tmp:
        for n, fn in enumerate([firewall, library_upgrade, null_surge, bad_filter, dependency_down, disk_full, nothing_wrong, two_changes]):
            w = World(random.Random(9000 + n))
            comp, cls, change = fn(w)
            ans = {"component": comp, "classes": cls, "change": change}
            w.write(Path(tmp) / fn.__name__)
            p = investigate(Path(tmp) / fn.__name__)
            ok, d = right(p, ans), p["diagnosis"] or {}
            tot[0] += ok
            tot[1] += naive(Path(tmp) / fn.__name__) == comp
            print("PASS" if ok else "MISS", f"{fn.__name__:16}", d.get("verdict", "FALSE_ALARM"), d.get("where"), d.get("failure_class"), d.get("confidence"), "| expected", comp, cls[0])
    print(f"DataCourt offline {tot[0]}/8, naive (component only) {tot[1]}/8")
