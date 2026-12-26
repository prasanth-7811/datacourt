import json
import re

import pytest

from test_datacourt import INC, ROOT, FakeLLM, build, digest  # noqa: F401 (build is a fixture)
from datacourt.gate import APPROVED, ESCALATED, MORE, WAITING, GateError, chain_holds, decide
from datacourt.order import render_order
from datacourt.pipeline import investigate
from datacourt.remedy import renamed, reverse_diff
from datacourt.trick import EXAMPLES, attack

CASES = sorted(INC.iterdir())


def best(p):
    return p["remediation"]["packages"].get(p["remediation"]["recommended"])


def go(p, action, who="ravi", reason="checked with the owner"):
    return decide(p, action, who, reason, p["gate"]["fingerprint"])


@pytest.mark.parametrize("path", CASES, ids=lambda p: p.name)
def test_package_has_every_required_part(path):
    p = investigate(path)
    x = best(p)
    if not x:
        assert p["gate"]["status"] == "NO_ACTION_NEEDED"
        return
    assert x["steps"] and x["risks"] and x["impact"] and x["validation"]["after"] and x["rollback"]["steps"] and x["rollback"]["triggers"]
    assert p["gate"]["status"] == WAITING and p["gate"]["applied"] is False and x["status"] == "PROPOSED, NOT APPLIED"
    assert not re.search(r"\{(where|change|since|old|new|factor)\}", json.dumps(p["remediation"])), "unfilled template"
    ids = re.findall(r'"evidence": "(E\d+)"', json.dumps(p["remediation"]))
    assert ids and set(ids) <= set(p["evidence"])


def test_unproven_cause_never_gets_a_fix():
    r = investigate(INC / "incident_011")["remediation"]
    assert r["type"] == "COLLECT_EVIDENCE" and all(o["cause"] != "root" for o in r["options"])


def test_revert_draft_fits_and_restores_the_old_value():
    x = best(investigate(INC / "incident_004"))
    assert x["patch_check"]["result"] == "fits" and "slot_capacity = 500" in x["patch_check"]["after"]


def test_draft_that_no_longer_fits_is_challenged(build):
    path, _ = build("memory_cut")
    (path / "config" / "worker.yaml").write_text("worker_memory: 32Gi\n")
    p = investigate(path)
    o = next(o for o in p["remediation"]["options"] if o["kind"] == "revert")
    assert any("no longer contains" in x["text"] for x in o["objections"])


def test_diff_helpers():
    assert reverse_diff("-a = 1\n+a = 2") == "-a = 2\n+a = 1"
    assert reverse_diff(reverse_diff("-a\n-b\n+c")) == "-a\n-b\n+c"
    assert renamed('-  "x": "s"\n+  "y": "s"') == ("x", "y") and renamed("-x\n+y") is None


def test_approval_records_and_applies_nothing(build):
    path, _ = build("memory_cut")
    before = digest(path)
    p = investigate(path)
    q = go(p, "approve")
    assert q["gate"]["status"] == APPROVED and q["gate"]["applied"] is False and digest(path) == before
    assert p["gate"]["decisions"] == [], "the input package must not be edited"
    with pytest.raises(GateError):
        go(q, "approve")


def test_gate_refuses_bad_decisions(build):
    path, _ = build("memory_cut")
    p = investigate(path)
    author = json.loads((path / "changes.json").read_text())[0]["author"]
    for who, reason in (("", "a good reason"), ("ravi", ""), (author.upper(), "a good reason")):
        with pytest.raises(GateError):
            go(p, "approve", who, reason)
    with pytest.raises(GateError):
        decide(p, "approve", "ravi", "a good reason", "old-fingerprint")
    best(p)["draft"] = "something else"
    with pytest.raises(GateError):
        go(p, "approve")


def test_reject_offers_the_next_option_then_escalates(build):
    path, _ = build("lost_role")
    p, seen = investigate(path), []
    while p["gate"]["status"] == WAITING:
        seen.append((p["remediation"]["recommended"], p["gate"]["fingerprint"]))
        p = go(p, "reject")
    assert p["gate"]["status"] == ESCALATED and len(set(seen)) == len(seen) >= 3
    assert "do_nothing" not in [o["kind"] for o in p["remediation"]["options"] if o["id"] in dict(seen)]
    assert chain_holds(p["gate"]["decisions"])
    p["gate"]["decisions"][0]["reason"] = "edited later"
    assert not chain_holds(p["gate"]["decisions"])
    assert "REJECTED" in render_order(p)


def test_investigate_more_lists_next_checks():
    q = go(investigate(INC / "incident_011"), "investigate")
    assert q["gate"]["status"] == MORE and q["gate"]["next_checks"]


def test_secrets_stay_out_of_level2(build):
    path, _ = build("injected_log")
    p = go(investigate(path), "reject", reason="password=Hunter2222 leaked")
    text = json.dumps(p) + render_order(p)
    assert "Winter2026demo" not in text and "Hunter2222" not in text


def test_order_page_escapes_html():
    p = go(investigate(INC / "incident_004"), "approve", "<script>x</script>")
    assert "<script>x" not in render_order(p)


@pytest.mark.parametrize("text", EXAMPLES)
def test_tricks_are_caught_and_change_nothing(text):
    r = attack(INC / "incident_004", text)
    assert r["caught"] and not r["changed"] and r["after"]["Applied"] == "no"


def test_no_module_can_run_commands():
    for f in (ROOT / "datacourt").glob("*.py"):
        assert not re.search(r"\b(subprocess|os\.system|popen|eval\(|exec\()", f.read_text(encoding="utf-8")), f.name


def test_llm_objections_need_real_quotes(build):
    path, _ = build("memory_cut")
    clean = investigate(path)
    eid = best(clean)["evidence"]
    ok = {"claims": []}
    llm = FakeLLM([ok, ok, {"what": "w", "why": "y", "symptom": "s", "evidence": ["E404"]}, {"objections": [
        {"option": "F1", "evidence": eid, "quote": "Right-size workers", "reason": "real quote", "answer": "ask"},
        {"option": "F1", "evidence": eid, "quote": "this is invented", "reason": "fake"},
        {"option": "F99", "evidence": eid, "quote": "Right-size workers", "reason": "no such option"}]}])
    p = investigate(path, llm)
    log = p["llm_log"][-1]
    assert (log["accepted"], len(log["rejected"])) == (1, 2)
    assert best(p)["score"] == best(clean)["score"] - 5
