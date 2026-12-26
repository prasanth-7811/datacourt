"""Level 2: the fix goes on trial. Reads the verdict, drafts fix options from the
playbooks, attacks each one with evidence and ranks the survivors.

Nothing here can change a system. Drafts are text. The only place a draft is
"applied" is a copy of the file in memory, to see whether it fits."""
import re
from pathlib import Path

import yaml

from .playbooks import _power_of_ten
from .tools import Blocked
from .triage import descendants, num

COMMON = Path(__file__).resolve().parent.parent / "remediation" / "common.yaml"
# How an option earns points. Rule-based and chosen by hand, like the Level 1 score.
POINTS = {"cause": {"root": 45, "contain": 15, "none": 0}, "undo": {"full": 25, "partial": 12, "none": 0},
          "scope": {"narrow": 20, "medium": 12, "wide": 4}, "diagnosis": 10, "objection": 5}
BAD_WHEN_HIGH = re.compile(r"freshness|rate|pct|latency|duration|null|duplicate|error|429|queue|backlog|disk|memory", re.I)
MARK = "PROPOSED, NOT APPLIED"


def _fill(x, v):
    """Fill {names} in nested templates. Unknown names stay as they are."""
    if isinstance(x, str):
        return re.sub(r"\{(\w+)\}", lambda m: str(v.get(m.group(1), m.group(0))), x)
    if isinstance(x, list):
        return [_fill(i, v) for i in x]
    if isinstance(x, dict):
        return {k: _fill(i, v) for k, i in x.items()}
    return x


def reverse_diff(diff):
    """Swap added and removed lines, block by block."""
    out, plus, minus = [], [], []

    def flush():
        out.extend(["-" + l for l in plus] + ["+" + l for l in minus])
        plus.clear()
        minus.clear()
    for l in diff.splitlines():
        if l[:1] == "+":
            plus.append(l[1:])
        elif l[:1] == "-":
            if plus:
                flush()
            minus.append(l[1:])
        else:
            flush()
            out.append(l)
    flush()
    return "\n".join(out)


def renamed(diff):
    """(old, new) if the diff renames exactly one quoted field."""
    get = lambda sign: re.findall(rf"(?m)^\{sign}\s*[\"'](\w+)[\"']\s*:", diff or "")
    old, new = get("-"), get("+")
    return (old[0], new[0]) if len(old) == len(new) == 1 and old != new else None


class Planner:
    def __init__(self, case, pkg):
        self.case, self.t, self.pkg, self.d = case, case.t, pkg, pkg["diagnosis"]
        self.where = self.d["where"]
        self.top = next((s for s in case.suspects if s["id"] == self.d["suspect"]), None)
        self.common = yaml.safe_load(COMMON.read_text(encoding="utf-8"))
        self.reach = descendants(case.edges, self.where) if self.where else set()
        self.lin = case.tri["lineage_evidence"]
        self.change = self.change_ev = None
        if self.top and self.top["change"]:
            self.change_ev, ch = self._call("get_changes", component=self.where)
            self.change = next((c for c in ch or [] if c["id"] == self.top["change"]), None)
        self.proof = next((c["evidence"] for c in self.top["claims"] if c["stance"] == "for"), self.lin) if self.top else self.lin
        self.shifts = {c: [a for a in v if a["kind"] == "metric"] for c, v in case.amap.items()}
        self.power = next((a for a in self.shifts.get(self.where, []) if _power_of_ten(a["raw"].get("ratio"))), None)

    def _call(self, name, **args):
        try:
            return self.t.call(name, "planner", **args)
        except Blocked:  # budget used up: carry on without this record
            return None, None

    # ---------- options ----------
    def options(self):
        since = self.d["when"] or self.case.onset
        v = {"where": self.where, "since": str(since).replace("T", " ")}
        if self.d["verdict"] != "ROOT_CAUSE_FOUND":
            specs = [self.common["collect_evidence"], self.common["contain"], self.common["do_nothing"]]
        else:
            specs = []
            if self.change:
                v["change"] = self.change["id"]
                if self.change.get("diff"):
                    specs.append(self.common["revert"])
                pair = renamed(self.change.get("diff"))
                if pair:
                    v["old"], v["new"] = pair
            if self.power:
                r = self.power["raw"]["ratio"]
                f = min((10, 100, 1000, .1, .01, .001), key=lambda k: abs(r / k - 1))
                v["factor"] = f"{f:g}"
            fits = {"any": True, "change": bool(self.change), "no_change": not self.change, "rename": "old" in v,
                    "power_of_ten": bool(self.power), "not_power_of_ten": not self.power}
            specs += [f for f in self.case.books[self.d["failure_class"]].get("fixes", []) if fits.get(f.get("when", "any"), False)]
            specs += [self.common["contain"], self.common["do_nothing"]]
        out = []
        for n, spec in enumerate(specs, 1):
            o = _fill({k: x for k, x in spec.items() if k != "when"}, v)
            o = {"id": f"F{n}", "kind": o.pop("id"), **o, "status": MARK, "evidence": self.change_ev or self.proof,
                 "objections": [], "patch_check": None}
            if o["kind"] == "revert":
                o["draft"], o["patch_check"] = self._revert_draft()
                o["rollback_draft"] = self._as_patch(self.change["diff"], self.change["files"])
            if o.get("draft"):
                o["draft"] = f"# {MARK}\n" + o["draft"].strip() + "\n"
            out.append(o)
        return out

    @staticmethod
    def _as_patch(diff, files):
        head = "\n".join(f"# file: {f}" for f in files)
        return f"{head}\n{diff}" if head else diff

    def _revert_draft(self):
        back = reverse_diff(self.change["diff"])
        check = {"result": "not checked", "detail": "The changed file is not in the evidence, so the draft could not be tried out.", "evidence": None}
        gone = [l[1:].strip() for l in back.splitlines() if l[:1] == "-" and l[1:].strip()]
        added = [l[1:].strip() for l in back.splitlines() if l[:1] == "+" and l[1:].strip()]
        _, names = self._call("list_files")
        base = lambda p: p.rsplit("/", 1)[-1]
        hit = next((n for f in self.change["files"] for n in names or [] if base(n) == base(f)), None)
        if hit:
            eid, res = self._call("read_file", path=hit)
            text = (res or {}).get("content", "")
            if not gone:
                check = {"result": "not checked", "detail": f"The draft only adds lines, so {hit} has nothing to match against.", "evidence": eid}
            elif all(text.count(l) == 1 for l in gone):
                after = text
                for i, l in enumerate(gone):
                    after = after.replace(l, added[i] if i < len(added) else "")
                check = {"result": "fits", "detail": f"Tried on an in-memory copy of {hit}: every line to replace was found exactly once.",
                         "evidence": eid, "before": text, "after": after}
            else:
                check = {"result": "does not fit", "detail": f"{hit} no longer contains the lines this draft would replace. Someone may have edited it since.",
                         "evidence": eid}
        return self._as_patch(back, self.change["files"]), check

    # ---------- the challenger ----------
    def challenge(self, o):
        def object_(severity, text, evidence, answer):
            o["objections"].append({"severity": severity, "text": text, "evidence": evidence, "answer": answer, "by": "challenger"})
        if o["cause"] == "contain":
            object_(3, f"It leaves the fault at {self.where} in place, so the problem returns.", self.proof, "Use it only to limit harm until the cause is fixed.")
            return
        if o["cause"] == "none":
            if o["kind"] == "do_nothing":
                object_(4, "Nothing in the evidence shows the fault clearing by itself.", self.proof, "None.")
            return
        if o["kind"] == "revert":
            ch = self.change
            later = [c for c in self._call("get_changes", component=self.where)[1] or [] if c["ts"] > ch["ts"] and set(c["files"]) & set(ch["files"])]
            if later:
                object_(2, f"{later[0]['id']} edited the same file afterwards, so a plain undo could remove that work too.", self.change_ev,
                        "Undo only the lines shown, not the whole file.")
            if ch["type"] == "schema":
                object_(2, "The source changed its contract on purpose. Others may already use the new name, and another team must agree.", self.change_ev,
                        "Ask the source owner who already reads the new name.")
            if ch["type"] in ("iam", "network"):
                object_(1, "It gives back access that someone chose to remove.", self.change_ev, "The security owner must confirm the access is still acceptable.")
            pc = o["patch_check"]
            if pc["result"] == "does not fit":
                object_(3, pc["detail"], pc["evidence"], "Write the change by hand against the current file.")
            elif pc["result"] == "not checked":
                object_(1, pc["detail"], pc["evidence"] or self.change_ev, "Try it on a branch before release.")
            if "[MASKED_" in o["draft"]:
                object_(1, "The draft holds a hidden secret, so it cannot be used as it is.", self.change_ev, "Take the value from the secret store, never from this file.")
        else:
            object_(1, "This exact setup has never run here, so there is no healthy history to compare with.", self.proof, "Test it on a copy first.")
        if self.d["confidence"] < 0.75:
            object_(1, f"The cause is {self.d['confidence']:.0%} sure, not certain.", self.proof, "Stop if the first check after release fails.")
        partial = [a for c in {self.where, *self.reach} for a in self.shifts.get(c, []) if re.search(r"row|count", a["raw"]["metric"]) and a["raw"]["after"]]
        if o.get("reprocess") and partial:
            a = partial[0]
            object_(1, "Some rows were still loaded during the fault, so reprocessing could count them twice.", a["evidence"],
                    "Replace the affected period instead of adding to it.")

    def score(self, o):
        p = {"removes the cause": POINTS["cause"][o["cause"]], "can be undone": POINTS["undo"][o["undo"]],
             "small scope": POINTS["scope"][o["scope"]],
             "diagnosis is sure": round(POINTS["diagnosis"] * self.d["confidence"]) if o["cause"] == "root" else 0,
             "objections": -POINTS["objection"] * sum(x["severity"] for x in o["objections"])}
        o["score_parts"], o["score"] = p, max(0, min(100, sum(p.values())))

    # ---------- the package ----------
    def impact(self, o):
        types = {n["id"]: n.get("type", "component") for n in self.case.b.nodes}
        hit = sorted(c for c in self.reach if c in self.case.amap)
        redo = sorted(c for c in self.reach | {self.where} if types.get(c) in ("table", "ingestion")) if o.get("reprocess") else []
        crit = self.pkg["triage"]["severity_basis"]["business_critical"]
        return {"touches": [self.where] if o["cause"] == "root" else [], "already_affected": hit, "at_risk": sorted(self.reach - set(hit)),
                "reprocess": redo, "reprocess_from": self.d["when"] or self.case.onset, "reprocess_to": "the time the fix is live",
                "minutes": o["minutes"], "minutes_basis": "Planning estimate from the playbook, not a measurement. Excludes reprocessing time.",
                "business_critical": crit, "evidence": self.lin,
                "if_we_wait": f"{len(hit) or 'No'} downstream component{'s are' if len(hit) != 1 else ' is'} already abnormal"
                              + (", and the alert is marked business critical." if crit else ".")}

    def validation(self, o):
        before, after = [], []
        if o["cause"] != "root":  # nothing is repaired, so recovery is not the test
            step = lambda c, w: {"check": c, "pass_when": w, "evidence": None, "done": False}
            after = [step("Affected reports", "each one shows the notice with the date the data became doubtful"),
                     step(f"Owner of {self.where}", "has confirmed they received this package"),
                     step("Next run of this case", "the cause is proven, and a fix can go on trial" if o["cause"] == "none" else "a proper fix has been proposed and approved")]
            return {"before": [], "after": after, "limits_basis": "This option repairs nothing, so the numbers are not expected to recover yet."}
        pc = o["patch_check"]
        if pc:
            before.append({"check": "The draft fits the current file", "pass_when": pc["detail"], "evidence": pc["evidence"],
                           "done": pc["result"] == "fits"})
        before.append({"check": "Try the fix on a copy, not on production", "pass_when": "It finishes and its output meets the limits below", "evidence": None, "done": False})
        if o.get("reprocess"):
            before.append({"check": "Take a snapshot of every table to be reprocessed", "pass_when": "The snapshot row count equals the live row count", "evidence": self.lin, "done": False})
        order = [self.where, *sorted(self.reach, key=lambda c: (len(descendants(self.case.edges, c)) * -1, c))]
        for c in order:
            for a in self.shifts.get(c, [])[:3]:
                r = a["raw"]
                b = r["before"]
                if BAD_WHEN_HIGH.search(r["metric"]):
                    lim = f"at or below {num(b * 1.2)}" if b else "back to 0"
                else:
                    lim = f"between {num(b * .8)} and {num(b * 1.2)}"
                after.append({"check": f"{c}: {r['metric']}", "pass_when": f"{lim} for 3 readings in a row (normal {num(b)}, during the fault {num(r['after'])})",
                              "evidence": a["evidence"], "done": False})
            kinds = {a["kind"]: a for a in self.case.amap.get(c, []) if a["kind"] != "metric"}
            if "run" in kinds:
                after.append({"check": f"{c}: runs", "pass_when": "the next 3 scheduled runs succeed", "evidence": kinds["run"]["evidence"], "done": False})
            if "log" in kinds:
                m = kinds["log"]["raw"]["message"]
                after.append({"check": f"{c}: errors", "pass_when": f"no new “{m[:90]}” for 60 minutes", "evidence": kinds["log"]["evidence"], "done": False})
        after.append({"check": f"Alert {self.pkg['alert'].get('alert_id', '')} at {self.pkg['alert']['component']}".replace("  ", " "), "pass_when": "it clears and stays clear for 60 minutes", "evidence": None, "done": False})
        return {"before": before, "after": after, "limits_basis": "Limits are the healthy level before the fault, plus or minus 20%."}

    def rollback(self, o):
        root = o["cause"] == "root"
        final = "Undoing the fix does not undo reprocessed data. That needs the snapshot, so do not reprocess without one." if o.get("reprocess") else None
        if o["undo"] == "partial":
            final = f"Part of this fix cannot be undone: {o['rollback'][-1]} {final or ''}".strip()
        return {"steps": o["rollback"] + (["Restore the reprocessed tables from the snapshot."] if o.get("reprocess") else []),
                "draft": f"# {MARK}. Use only if the fix must be undone.\n{o['rollback_draft']}\n" if o.get("rollback_draft") else None,
                "triggers": ["Any check after release fails twice in a row.", "A component that was healthy becomes abnormal.",
                             f"{self.where} has not recovered within {max(30, 2 * o['minutes'])} minutes."] if root else ["The owner asks for it."],
                "point_of_no_return": final}

    def package(self, o):
        """Everything a person needs to decide on one option."""
        risks = [dict(r) for r in o["risks"]]
        level = {1: "low", 2: "medium", 3: "high", 4: "high"}
        risks += [{"risk": x["text"], "likelihood": level[x["severity"]], "impact": "medium", "mitigation": x["answer"], "evidence": x["evidence"]}
                  for x in o["objections"]]
        if o.get("reprocess"):
            risks.append({"risk": "Reprocessing replaces data people may already have used.", "likelihood": "medium", "impact": "medium",
                          "mitigation": "Snapshot first, and tell report owners which dates will change."})
        return {**{k: o[k] for k in ("id", "kind", "title", "why", "steps", "cause", "score", "status", "patch_check", "evidence")}, "draft": o.get("draft"),
                "risks": risks, "impact": self.impact(o), "validation": self.validation(o), "rollback": self.rollback(o)}


TYPE = {"root": "FIX", "contain": "CONTAIN_AND_ESCALATE", "none": "COLLECT_EVIDENCE"}


def choose(options, rejected=()):
    """Best option that is still open. Waiting is never recommended."""
    live = [o for o in options if o["id"] not in rejected and o["kind"] != "do_nothing"]
    # an unproven cause must not lead to a change, so evidence comes first there
    ask = [o for o in live if o["kind"] == "collect_evidence"]
    return ask[0] if ask else max(live, key=lambda o: o["score"], default=None)


def propose(case, pkg, review=None):
    """Returns the remediation section. `review(options)` may add LLM objections."""
    if not pkg["diagnosis"]:
        return {"type": "NO_ACTION", "options": [], "recommended": None, "packages": {}, "revision": 1, "rejected": [],
                "note": "False alarm. Nothing is broken, so no fix is proposed. Consider adding the planned event to the alert rule."}
    p = Planner(case, pkg)
    options = p.options()
    for o in options:
        p.challenge(o)
    if review:
        review(options)
    for o in options:
        p.score(o)
    best = choose(options)
    packs = {o["id"]: p.package(o) for o in options if o["kind"] != "do_nothing"}
    keep = ("id", "kind", "title", "why", "cause", "undo", "scope", "minutes", "objections", "score", "score_parts", "status")
    return {"type": TYPE[best["cause"]], "recommended": best["id"], "revision": 1, "rejected": [], "packages": packs,
            "options": [{k: o[k] for k in keep} for o in sorted(options, key=lambda o: -o["score"])],
            "score_basis": POINTS, "note": "Drafts only. DataCourt has no tool that can apply them."}
