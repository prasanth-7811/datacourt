"""The trial. Detective names suspects and gathers support. Defender tries to
clear each one. Judge scores only claims that cite ledger evidence."""
import json
import re
from datetime import timedelta

from .bundle import ts
from .playbooks import match
from .triage import ancestors, descendants

MAX_SUSPECTS = 6
SCORE = {"k": 1.5, "against": 2.0, "cap": 0.95, "per_missing": 0.12, "convict": 0.60, "margin": 0.10, "clear": 3.0}
STOP = set("select from where and the with not null true false else then case when that this into order group error warn "
           "failed failure time table column value values name count total load loads rows data return import config".split())


def idents(text):
    """Distinctive identifiers, such as column or role names."""
    return {w for w in re.findall(r"[a-z][a-z0-9]*(?:[_.][a-z0-9]+)+", text.lower()) if w not in STOP}


def is_cosmetic(change):
    """True if the diff has no line that could alter behaviour."""
    if not change.get("diff"):
        return False
    if change["files"] and all(re.search(r"\.(css|scss|md|txt|svg|png|rst)$", f, re.I) for f in change["files"]):
        return True
    body = [l[1:].strip() for l in change["diff"].splitlines() if re.match(r"[+-](?![+-])", l)]
    return all(not l or re.match(r"(#|--|//|/\*|\*)", l) for l in body)


class Case:
    def __init__(self, bundle, tools, books, tri, amap, edges):
        self.b, self.t, self.books, self.tri, self.amap, self.edges = bundle, tools, books, tri, amap, edges
        self.alert = bundle.alerts[0]
        self.onset = min((a[0]["ts"] for a in amap.values()), default=self.alert["fired_at"])
        self.suspects, self.loops, self.n = [], [], 0

    # ---------- claims ----------
    def claim(self, s, stance, weight, text, evidence, actor, kind="check", quote=None):
        assert evidence in self.t.ledger, "a claim must cite the ledger"
        if any(c["text"] == text for c in s["claims"]):
            return
        s["claims"].append({"stance": stance, "weight": weight, "text": text, "evidence": evidence,
                            "actor": actor, "kind": kind, **({"quote": quote} if quote else {})})

    def total(self, s, stance, kind=None):
        return sum(c["weight"] for c in s["claims"] if c["stance"] == stance and kind in (None, c["kind"]))

    # ---------- detective ----------
    def _classify(self, component, change):
        le, logs = self.t.call("new_log_events", "detective", component=component)
        me, shifts = self.t.call("detect_shifts", "detective", component=component)
        re_, runs = self.t.call("get_runs", "detective", component=component)
        ce, _ = self.t.call("get_changes", "detective", component=component)
        src = {"logs": le, "metrics": me, "runs": re_, "changes": ce}
        best, hits = "unknown", []
        for pid, book in self.books.items():
            h = list(match(book, logs, shifts, runs["anomalies"], change))
            if sum(x[0] for x in h) > sum(x[0] for x in hits):
                best, hits = pid, h
        if sum(x[0] for x in hits) < 2:
            best, hits = "unknown", []
        return best, [(w, m, src[s], q) for w, m, s, q in hits]

    def add_suspect(self, component, change=None, when=None, cls=None, by="detective"):
        for s in self.suspects:
            if s["component"] == component and s["change"] == (change and change["id"]):
                return s
        guess, hits = self._classify(component, None if change and is_cosmetic(change) else change)
        self.n += 1
        s = {"id": f"S{self.n}", "component": component, "class": cls or guess, "change": change and change["id"],
             "trigger_ts": when or (change and change["ts"]) or self.onset, "claims": [], "missing": [],
             "raised_by": by, "status": "open"}
        first = self.amap.get(component, [None])[0]
        s["statement"] = (f"{change['type'].upper() if change['type'] == 'iam' else change['type'].capitalize()} change {change['id']} on {component}: \"{change['message']}\"" if change
                          else f"Fault inside {component}: {first['text']}" if first else f"Fault at {component}")
        for w, m, e, q in hits:
            self.claim(s, "for", w, f"{m[0].upper()}{m[1:]} at {component}", e, "detective", "mechanism", q)
        self.suspects.append(s)
        return s

    def detect_suspects(self):
        lo = (ts(self.onset) - timedelta(hours=24)).isoformat()
        for c in self.t.call("get_changes", "detective")[1]:
            if lo <= c["ts"] <= self.alert["fired_at"]:
                self.add_suspect(c["component"], c)
        real = {c["component"] for c in self.b.changes if not is_cosmetic(c) and c["ts"] <= self.onset}
        for comp, a in sorted(self.amap.items(), key=lambda kv: kv[1][0]["ts"]):
            if comp not in real:
                self.add_suspect(comp, when=a[0]["ts"])
        # short list: strongest mechanism first, then most upstream
        self.suspects.sort(key=lambda s: (-self.total(s, "for"), len(ancestors(self.edges, s["component"]))))
        dropped = self.suspects[MAX_SUSPECTS:]
        self.suspects = self.suspects[:MAX_SUSPECTS]
        return [s["statement"] for s in dropped]

    def prosecute(self, s):
        """Generic support that applies to every failure class."""
        comp, lin = s["component"], self.tri["lineage_evidence"]
        reach = descendants(self.edges, comp) | {comp}
        if self.alert["component"] in reach:
            hit = [c for c in self.amap if c in reach]
            if hit:
                self.claim(s, "for", round(len(hit) / len(self.amap), 2),
                           f"{len(hit)} of {len(self.amap)} abnormal components sit at or below {comp}", lin, "detective")
        if s["change"]:
            ce, changes = self.t.call("get_changes", "detective", component=comp)
            ch = next(c for c in changes if c["id"] == s["change"])
            gap = (ts(self.onset) - ts(ch["ts"])).total_seconds() / 60
            if 0 <= gap <= 90:
                self.claim(s, "for", 1, f"The change landed {gap:.0f} min before the first anomaly", ce, "detective")
            words = idents(ch["message"] + "\n" + "\n".join(l for l in ch.get("diff", "").splitlines() if l[:1] in "+-"))
            for d in sorted(reach & set(self.amap)):
                le, logs = self.t.call("new_log_events", "detective", component=d)
                same = sorted(words & idents(" ".join(e["message"] for e in logs)))
                if same:
                    self.claim(s, "for", 2, f"'{same[0]}' appears both in the diff and in new errors at {d}", le, "detective",
                               "fingerprint", same[0])
                    break
        elif self.amap.get(comp) and self.amap[comp][0]["ts"] == self.onset:
            self.claim(s, "for", 1, f"{comp} shows the earliest anomaly in the case", self.amap[comp][0]["evidence"], "detective")
        # No playbook fits, but the component itself said something new right at the onset.
        # A lone warning is not enough: a metric or run there must be abnormal too.
        backed = any(a["kind"] != "log" for a in self.amap.get(comp, []))
        if s["class"] == "unknown" and backed and not (s["change"] and is_cosmetic(ch)):
            for a in self.amap.get(comp, []):
                if a["kind"] == "log" and abs((ts(a["ts"]) - ts(self.onset)).total_seconds()) <= 1800:
                    self.claim(s, "for", 1, f"{comp} logged a new message when the trouble began", a["evidence"], "detective",
                               "fingerprint", a["raw"]["message"])
                    break
        pe, past = self.t.call("search_past_incidents", "detective", text=f"{s['class'].replace('_', ' ')} {s['statement']}")
        if any(p.get("class") == s["class"] for p in past):
            self.claim(s, "for", 0.5, "A past incident had the same failure class", pe, "detective")

    # ---------- defender ----------
    def defend(self, s):
        comp, lin = s["component"], self.tri["lineage_evidence"]
        reach = descendants(self.edges, comp) | {comp}
        if self.alert["component"] not in reach:
            self.claim(s, "against", 3, f"{comp} is not upstream of the alerting component, so it cannot cause this", lin, "defender")
        if s["change"]:
            ce, changes = self.t.call("get_changes", "defender", component=comp)
            ch = next(c for c in changes if c["id"] == s["change"])
            if ch["ts"] > self.onset:
                self.claim(s, "against", 3, "The change happened after the first anomaly", ce, "defender")
            if is_cosmetic(ch):
                self.claim(s, "against", 3, "The diff only touches styling, comments or docs", ce, "defender",
                           quote=ch["files"][0] if ch["files"] else None)
            re_, runs = self.t.call("get_runs", "defender", component=comp)
            ok = [r for r in runs["runs"] if r["status"] == "success" and ch["ts"] <= r["start"] and (r["end"] or "") < self.onset]
            if len(ok) >= 2:
                self.claim(s, "against", 2, f"{len(ok)} runs succeeded after this change and before the first anomaly", re_, "defender")
        elif self.amap.get(comp):
            up = [u for u in ancestors(self.edges, comp) if u in self.amap and self.amap[u][0]["ts"] <= self.amap[comp][0]["ts"]]
            if up:
                u = min(up, key=lambda x: self.amap[x][0]["ts"])
                self.claim(s, "against", 2, f"{u}, upstream of {comp}, went wrong first or at the same moment, so this looks like a downstream symptom",
                           self.amap[u][0]["evidence"], "defender")

    def cross_examine(self):
        """Round 2: does a stronger upstream suspect explain this one?"""
        added = 0
        live = [s for s in self.suspects if self.total(s, "against") < SCORE["clear"]]
        for s in live:
            for u in live:
                strong = self.total(u, "for", "mechanism") + self.total(u, "for", "fingerprint")
                if u is not s and u["component"] in ancestors(self.edges, s["component"]) and strong >= 3 \
                        and u["trigger_ts"] <= s["trigger_ts"] and self.total(u, "against") == 0:
                    c = next(c for c in u["claims"] if c["kind"] in ("mechanism", "fingerprint"))
                    n = len(s["claims"])
                    self.claim(s, "against", 2, f"{u['id']} ({u['component']}) is upstream, came first and explains this", c["evidence"], "defender")
                    added += len(s["claims"]) - n
        self.loops.append({"round": 2, "reason": "test survivors against stronger upstream suspects", "new_claims": added})

    def find_gaps(self, s):
        for c in sorted((ancestors(self.edges, s["component"]) | {s["component"]})):
            _, cov = self.t.call("coverage", "defender", component=c)
            if not any(cov.values()):
                s["missing"].append(f"no logs, metrics or runs for {c}")
        if not any(c["kind"] == "mechanism" for c in s["claims"]) and s["class"] != "unknown":
            s["missing"].append(self.books[s["class"]].get("missing_hint", ""))
        elif s["class"] == "unknown":
            s["missing"].append(self.books["unknown"]["missing_hint"])

    # ---------- judge ----------
    def hard(self, s):
        """(cleared, confidence) from checks alone, ignoring every LLM claim."""
        f, a = (self.total(s, x) - self.total(s, x, "llm") for x in ("for", "against"))
        return a >= 2, round(min(f / (f + SCORE["k"] + SCORE["against"] * a), SCORE["cap"] - SCORE["per_missing"] * len(s["missing"])), 2)

    def judge(self):
        for s in self.suspects:
            f, a, m = self.total(s, "for"), self.total(s, "against"), len(s["missing"])
            raw = f / (f + SCORE["k"] + SCORE["against"] * a)
            s["confidence"] = round(min(raw, SCORE["cap"] - SCORE["per_missing"] * m, SCORE["cap"]), 2)
            s["confidence"] = max(s["confidence"], 0.0)
            s["score"] = {"for": round(f, 2), "against": round(a, 2), "missing": m}
            s["status"] = "cleared" if a >= 2 else "unproven"
        rank = sorted(self.suspects, key=lambda s: (-s["confidence"], s["id"]))
        top = rank[0] if rank else None
        rivals = [s for s in rank[1:] if s["status"] != "cleared"]
        why = None
        if not top:
            why = "No suspect could be named from the available evidence."
        elif top["confidence"] < SCORE["convict"] or top["status"] == "cleared":
            why = f"The best suspect reaches only {top['confidence']:.0%}, below the {SCORE['convict']:.0%} needed."
        elif rivals and top["confidence"] - rivals[0]["confidence"] < SCORE["margin"]:
            why = f"{top['id']} and {rivals[0]['id']} are too close to separate."
        if not why:  # an LLM may widen a lead the checks show, but never create or reverse one
            out, base = self.hard(top)
            level = [s for s in rank[1:] if not self.hard(s)[0] and (out or self.hard(s)[1] >= base)]
            if level:
                why = f"The checks alone do not put {top['id']} ahead of {level[0]['id']}. Only an AI argument separates them, and that is not proof."
        if not why:
            top["status"] = "convicted"
        return top, why


def quote_holds(quote, result):
    norm = lambda x: re.sub(r"\s+", " ", x).strip().lower()
    q = norm(str(quote))
    return len(q) >= 4 and q in norm(json.dumps(result, ensure_ascii=False).replace('\\"', '"').replace("\\n", " "))
