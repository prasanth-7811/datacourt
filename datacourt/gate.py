"""The human gate. A person approves, rejects or asks for more evidence.
Approval is a record, not a trigger: no code in this project applies a fix."""
import copy
import hashlib
import json
from datetime import datetime, timezone

from .guard import mask
from .remedy import TYPE, choose

WAITING, APPROVED, MORE, ESCALATED = "AWAITING_HUMAN_REVIEW", "APPROVED_NOT_APPLIED", "MORE_EVIDENCE_REQUESTED", "ESCALATED_NO_OPTIONS_LEFT"


class GateError(Exception):
    pass


def _sha(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def fingerprint(pkg):
    """Identifies exactly what a person is asked to approve."""
    r, d = pkg["remediation"], pkg["diagnosis"] or {}
    return _sha({"incident": pkg["incident"], "diagnosis": {k: d.get(k) for k in ("verdict", "what", "where", "when", "confidence")},
                 "revision": r["revision"], "package": r["packages"].get(r["recommended"])})[:16]


def open_gate(pkg):
    need = pkg["remediation"]["recommended"] is not None
    return {"status": WAITING if need else "NO_ACTION_NEEDED", "applied": False, "decisions": [],
            "fingerprint": fingerprint(pkg) if need else None,
            "note": "Nothing was changed on any system." + (" The agent has stopped and is waiting for a person." if need else "")}


def decide(pkg, action, who, reason, seen):
    """Return a new package with the decision recorded. `seen` is the fingerprint the person was shown."""
    p = copy.deepcopy(pkg)
    g, r = p["gate"], p["remediation"]
    who, reason = str(who).strip(), mask(str(reason).strip())
    if action not in ("approve", "reject", "investigate"):
        raise GateError("Choose approve, reject or investigate.")
    if g["status"] != WAITING:
        raise GateError("This case is not waiting for a decision.")
    if not who:
        raise GateError("Enter your name. Every decision needs a named person.")
    if len(reason) < 5:
        raise GateError("Enter a short reason. It is kept with the decision.")
    if seen != g["fingerprint"] or fingerprint(p) != g["fingerprint"]:
        raise GateError("The package changed after you opened it. Read the current version, then decide.")
    top = next((s for s in p["suspects"] if s["id"] == p["diagnosis"]["suspect"]), None)
    author = next((c.get("author") for v in p["evidence"].values() if v["tool"] == "get_changes" for c in v["result"]
                   if top and c["id"] == top["change"]), None)
    if action == "approve" and author and who.lower() == author.lower():
        raise GateError(f"{author} wrote the change that caused this incident, so someone else must approve the fix.")
    prev = g["decisions"][-1]["hash"] if g["decisions"] else ""
    rec = {"action": action, "by": who, "reason": reason, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "option": r["recommended"], "revision": r["revision"], "fingerprint": seen, "applied": False, "previous": prev}
    rec["hash"] = _sha(rec)
    g["decisions"].append(rec)
    if action == "approve":
        g["status"], g["note"] = APPROVED, "Approved for a person to carry out. DataCourt has applied nothing and cannot."
    elif action == "investigate":
        g["status"], g["note"] = MORE, "More evidence was requested. Add it to the case and run it again."
        g["next_checks"] = (p["diagnosis"]["missing_evidence"] or []) + [f"{c['check']}: {c['pass_when']}" for c in
                                                                       r["packages"][r["recommended"]]["validation"]["before"] if not c["done"]]
    else:
        r["rejected"].append(r["recommended"])
        nxt = choose(r["options"], r["rejected"])
        if nxt:
            r.update(recommended=nxt["id"], revision=r["revision"] + 1, type=TYPE[nxt["cause"]])
            g["fingerprint"] = fingerprint(p)
            g["note"] = "The rejected option was withdrawn and the next best one needs its own approval. Nothing was changed on any system."
        else:
            r["recommended"] = None
            g["status"], g["fingerprint"], g["note"] = ESCALATED, None, "Every option was rejected. A person must take over. Nothing was changed on any system."
    return p


def chain_holds(decisions):
    """True if no decision was edited, reordered or removed from the middle."""
    prev = ""
    for d in decisions:
        if d["previous"] != prev or d["hash"] != _sha({k: v for k, v in d.items() if k != "hash"}):
            return False
        prev = d["hash"]
    return True
