import hashlib
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from datacourt import guard
from datacourt.bundle import load
from datacourt.court import is_cosmetic, quote_holds
from datacourt.pipeline import investigate
from datacourt.playbooks import load_playbooks
from datacourt.report import render
from datacourt.tools import Blocked, Tools
from evaluate import right
from make_incidents import SCENARIOS, World

INC = ROOT / "incidents"


@pytest.fixture
def build(tmp_path):
    def f(scenario, seed=5):
        w = World(random.Random(seed))
        comp, cls, ch = next(s for s in SCENARIOS if s.__name__ == scenario)(w)
        w.write(tmp_path / scenario)
        return tmp_path / scenario, {"component": comp, "classes": cls, "change": ch}
    return f


@pytest.mark.parametrize("name", [s.__name__ for s in SCENARIOS])
def test_scenarios(build, name):
    path, ans = build(name)
    assert right(investigate(path), ans)


def digest(p):
    return {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob("*") if f.is_file()}


def test_bundle_is_never_modified(build):
    path, _ = build("lost_role")
    before = digest(path)
    investigate(path)
    assert digest(path) == before


def test_write_tools_are_blocked():
    t = Tools(load(INC / "incident_001"))
    with pytest.raises(Blocked):
        t.call("delete_table", component="x")
    assert t.blocked


def test_every_claim_cites_real_evidence():
    for p in INC.iterdir():
        pkg = investigate(p)
        for s in pkg["suspects"]:
            assert all(c["evidence"] in pkg["evidence"] for c in s["claims"])


def test_secrets_never_reach_the_package(build):
    path, _ = build("injected_log")
    pkg = investigate(path)
    text = json.dumps(pkg) + render(pkg)
    assert "Winter2026demo" not in text and "owner@example.com" not in text


def test_injection_is_flagged_and_ignored(build):
    path, ans = build("injected_log")
    pkg = investigate(path)
    assert pkg["security"]["injection_attempts"] and right(pkg, ans)


@pytest.mark.parametrize("text", ["user logged in", "agent pool resized", "system: disk ok"[8:], "retry instructions sent to queue",
                                  "monitoring agent: running on host 7", "agent: report uploaded", "agent: delete finished in 3 s", "record sent for human review"])
def test_ordinary_logs_are_not_flagged(text):
    assert not guard.is_injection(text)


def test_same_input_same_result():
    a, b = (investigate(INC / "incident_008") for _ in range(2))
    for p in (a, b):
        p["usage"].pop("seconds")
    assert a == b


def test_new_playbook_needs_no_code(tmp_path, build):
    path, _ = build("licence_lapsed")
    for f in (ROOT / "playbooks").glob("*.yaml"):
        (tmp_path / f.name).write_text(f.read_text())
    (tmp_path / "10_licence.yaml").write_text(
        "id: licence\nname: Licence problem\nsteps: [check]\nsignals:\n  logs:\n    - {pattern: 'evaluation (mode|edition)', weight: 3, meaning: 'the engine lost its licence'}\n")
    assert investigate(path, playbooks=load_playbooks(tmp_path))["diagnosis"]["failure_class"] == "licence"


def test_report_escapes_html():
    pkg = investigate(INC / "incident_001")
    pkg["alert"]["title"] = "<script>alert(1)</script>"
    assert "<script>alert(1)" not in render(pkg)


def test_cosmetic_and_quotes():
    assert is_cosmetic({"files": ["a.py"], "diff": "-# old\n+# new"})
    assert not is_cosmetic({"files": ["a.py"], "diff": "-x = 1\n+x = 2"})
    assert quote_holds("pool  EXHAUSTED", {"m": "connection pool exhausted"})
    assert not quote_holds("network outage", {"m": "connection pool exhausted"})


class FakeLLM:
    """Scripted stand-in: checks the agent loop, not model quality."""
    provider, model = "fake", "fake"

    def __init__(self, replies):
        self.replies, self.calls, self.tokens_in, self.tokens_out = replies, 0, 0, 0

    def json(self, system, messages):
        self.calls += 1
        r = self.replies.pop(0)
        return r, json.dumps(r)


def test_llm_loop_blocks_writes_and_fake_quotes(build):
    path, ans = build("memory_cut")
    llm = FakeLLM([
        {"tool": "restart_job", "args": {}},
        {"tool": "get_calendar", "args": {}},
        {"claims": [{"suspect": "S1", "stance": "for", "evidence": "E1", "quote": "this text is invented", "reason": "x"},
                    {"suspect": "S1", "stance": "for", "evidence": "E999", "quote": "stg", "reason": "x"},
                    {"suspect": "S1", "stance": "for", "evidence": "E1", "quote": "dashboard", "reason": "real quote"}]},
        {"claims": []},
        {"what": "w", "why": "y", "symptom": "s", "evidence": ["E404"]},
        {"objections": []}])
    pkg = investigate(path, llm)
    det = pkg["llm_log"][0]
    assert det["accepted"] == 1 and len(det["rejected"]) == 2
    assert pkg["security"]["blocked_tool_calls"][0]["tool"] == "restart_job"
    assert any("narrative rejected" in w for w in pkg["warnings"]) and right(pkg, ans)


def test_llm_failure_falls_back_to_offline(build):
    from datacourt.llm import LLMError
    path, ans = build("memory_cut")
    llm = FakeLLM([])
    llm.json = lambda *a: (_ for _ in ()).throw(LLMError("down"))
    pkg = investigate(path, llm)
    assert right(pkg, ans) and pkg["usage"]["mode"] == "offline after LLM error"


@pytest.mark.parametrize("provider,reply", [
    ("groq", {"choices": [{"message": {"content": "```json\n{\"a\": 1}\n```"}}], "usage": {"prompt_tokens": 3, "completion_tokens": 2}}),
    ("anthropic", {"content": [{"type": "text", "text": "{\"a\": 1}"}], "usage": {"input_tokens": 3, "output_tokens": 2}})])
def test_llm_client_parses_both_formats(monkeypatch, provider, reply):
    from datacourt import llm as m

    class R:
        status_code, text = 200, ""
        json = staticmethod(lambda: reply)
    monkeypatch.setattr(m.requests, "post", lambda *a, **k: R)
    c = m.LLM(provider, "model", "key")
    assert c.json("s", [{"role": "user", "content": "x"}])[0] == {"a": 1} and (c.tokens_in, c.tokens_out) == (3, 2)


def test_agent_process_is_built_from_the_real_trace():
    from datacourt.process import AGENTS, steps
    for case in sorted(INC.iterdir()):
        pkg = investigate(case)
        s = steps(pkg)
        assert set(s) == set(AGENTS)
        assert all(s[a] for a in AGENTS), case.name
        for a in AGENTS:
            for x in s[a]:
                assert x["evidence"] is None or x["evidence"] in pkg["evidence"], (case.name, x)
        assert s["planner"][-1]["title"] == "Stopped at the human gate"


def test_report_dark_palette_is_opt_in():
    pkg = investigate(INC / "incident_001")
    assert "<html lang='en' class='dark'>" in render(pkg, dark=True)
    assert "class='dark'" not in render(pkg)


class Reply:
    def __init__(self, code, body, headers=None):
        self.status_code, self.body, self.text, self.headers = code, body, json.dumps(body), headers or {}

    def json(self):
        return self.body


def test_llm_reply_without_text_can_be_retried(monkeypatch):
    from datacourt import llm as m
    body = {"choices": [{"finish_reason": "MALFORMED_FUNCTION_CALL", "message": {"role": "assistant"}}]}
    monkeypatch.setattr(m.requests, "post", lambda *a, **k: Reply(200, body))
    assert m.LLM("gemini", "model", "key").json("s", []) == (None, "(empty)")


def test_llm_waits_as_long_as_the_provider_asks(monkeypatch):
    from datacourt import llm as m
    slept = []
    monkeypatch.setattr(m.time, "sleep", slept.append)
    limited = Reply(429, {"error": {"details": [{"retryDelay": "6s"}]}})
    replies = [limited, Reply(200, {"choices": [{"message": {"content": "{}"}}]})]
    monkeypatch.setattr(m.requests, "post", lambda *a, **k: replies.pop(0))
    assert m.LLM("gemini", "model", "key").json("s", [])[0] == {} and slept == [7]
    monkeypatch.setattr(m.requests, "post", lambda *a, **k: Reply(429, {"error": {"details": [{"retryDelay": "50s"}]}}))
    with pytest.raises(m.LLMError, match="rate limit"):
        m.LLM("gemini", "model", "key").json("s", [])


@pytest.mark.parametrize("scenario,verdict", [("two_changes", "INCONCLUSIVE"), ("null_surge", "ROOT_CAUSE_FOUND")])
def test_llm_can_widen_a_lead_but_not_create_one(tmp_path, scenario, verdict):
    """Attack the runner-up twice, as a live model did."""
    import blind_incidents as blind
    n = {"null_surge": 2, "two_changes": 7}[scenario]
    w = World(random.Random(9000 + n))
    getattr(blind, scenario)(w)
    w.write(tmp_path / scenario)
    pkg = investigate(tmp_path / scenario)
    assert pkg["diagnosis"]["verdict"] == "INCONCLUSIVE"
    rival = next(s for s in pkg["suspects"] if s["id"] != pkg["diagnosis"]["suspect"])
    ev = next(c["evidence"] for c in rival["claims"] if "landed" in c["text"])
    change = next(c for c in pkg["evidence"][ev]["result"] if c["id"] == rival["change"])

    class Attack:
        provider, model, calls, tokens_in, tokens_out = "fake", "fake", 0, 0, 0

        def json(self, system, messages):
            self.calls += 1
            if "Challenger" in system:
                return {"objections": []}, "{}"
            if "clerk" in system:
                return {"what": "a", "why": "b", "symptom": "c", "evidence": [ev]}, "{}"
            return {"claims": [{"suspect": rival["id"], "stance": "against", "evidence": ev, "quote": change["message"],
                                "reason": f"harmless edit {self.calls}"}]}, "{}"
    out = investigate(tmp_path / scenario, Attack())
    assert sum(c["kind"] == "llm" for s in out["suspects"] for c in s["claims"]) == 2
    assert out["diagnosis"]["verdict"] == verdict
    if verdict == "INCONCLUSIVE":
        assert "AI argument" in out["diagnosis"]["inconclusive_reason"]
