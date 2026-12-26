"""The approval package as one self-contained page: what a person reads before
deciding. Also draws the impact map."""
from .report import CSS, JS, SEVERITY, _hint, _short, _signal, e

EXTRA = """
.facts{grid-template-columns:2fr repeat(4,minmax(110px,1fr))}@media(max-width:760px){.facts{grid-template-columns:1fr 1fr}}
.stamp{display:inline-block;font:700 13px/1 ui-monospace,Consolas,monospace;letter-spacing:.12em;padding:9px 14px;border:2px solid var(--amber);color:var(--amber);border-radius:6px;background:var(--amber-bg)}
.stamp.ok{border-color:var(--green);color:var(--green);background:var(--green-bg)}.stamp.no{border-color:var(--red);color:var(--red);background:var(--red-bg)}
.top{display:flex;gap:20px;justify-content:space-between;align-items:flex-start;flex-wrap:wrap}.top>div:first-child{flex:1;min-width:280px}
.fix{font:600 22px/1.35 Georgia,Cambria,serif;margin:8px 0}
pre.draft{margin:12px 0 0;padding:14px 16px;border-radius:10px;border:1px solid var(--line);background:var(--soft);white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.6 ui-monospace,Consolas,monospace}
.add{color:var(--green)}.del{color:var(--red)}.com{color:var(--mut)}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th{font-size:12px;text-align:left;color:var(--mut);font-weight:600}
th,td{padding:9px 12px 9px 0;border-bottom:1px solid var(--line);vertical-align:top}tr:last-child td{border:0}
.lv{font-weight:700;white-space:nowrap}.lv.high{color:var(--red)}.lv.medium{color:var(--amber)}.lv.low{color:var(--green)}
tr.pick td{background:var(--green-bg)}tr.pick td:first-child{padding-left:8px}
.card h3{margin:0 0 8px;font-size:15px}.card h3:not(:first-child){margin-top:18px}.card ol,.card ul{margin:0;padding-left:20px}.card li{margin:5px 0}
.map{overflow-x:auto}.map svg{display:block;min-width:720px;width:100%;height:auto}
.key{display:flex;gap:18px;flex-wrap:wrap;font-size:13px;color:var(--mut);margin-top:10px}.key i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px;border:2px solid}
code{font:13px ui-monospace,Consolas,monospace;overflow-wrap:anywhere}
"""


def lineage_map(p):
    """Left-to-right map: the culprit, what already broke, and what is at risk."""
    lin = next((v["result"] for v in p["evidence"].values() if v["tool"] == "get_lineage"), None)
    r = p["remediation"]
    if not lin or not lin["nodes"] or not r["packages"]:
        return ""
    im = (r["packages"].get(r["recommended"]) or next(iter(r["packages"].values())))["impact"]
    ids, edges = [n["id"] for n in lin["nodes"]], [tuple(x) for x in lin["edges"]]
    depth = dict.fromkeys(ids, 0)
    for _ in ids:  # longest path; the bound also stops on a cyclic graph
        for a, b in edges:
            if a in depth and b in depth and depth[b] <= depth[a] < len(ids):
                depth[b] = depth[a] + 1
    for n in ids:  # a source sits right before the first thing that uses it
        kids = [depth[b] for a, b in edges if a == n and b in depth]
        if kids and not any(b == n for _, b in edges):
            depth[n] = max(0, min(kids) - 1)
    linked = {x for ed in edges for x in ed}
    cols = {}
    for n in ids:
        if n in linked:
            cols.setdefault(depth[n], []).append(n)
    if not cols:
        return ""
    W, H, GX, GY = 178, 54, 48, 26
    rows = max(len(c) for c in cols.values())
    height, pos = rows * (H + GY) + 10, {}
    for x, d in enumerate(sorted(cols)):
        off = (height - len(cols[d]) * (H + GY) + GY) / 2
        for y, n in enumerate(cols[d]):
            pos[n] = (4 + x * (W + GX), off + y * (H + GY))
    width = len(cols) * (W + GX) - GX + 8
    culprit = p["diagnosis"]["where"]
    proven = p["diagnosis"]["verdict"] == "ROOT_CAUSE_FOUND"

    def look(n):
        if n == culprit:
            return "var(--red)", "var(--red-bg)", "Cause" if proven else "Best guess, not proven"
        if n in im["already_affected"]:
            return "var(--amber)", "var(--amber-bg)", "Already abnormal"
        if n in im["at_risk"]:
            return "var(--accent)", "var(--accent-bg)", "At risk"
        return "var(--line)", "var(--card)", "Not affected"
    o = [f"<svg viewBox='0 0 {width} {height:.0f}' role='img' aria-label='Impact map of the pipeline'>"]
    for a, b in edges:
        if a in pos and b in pos:
            (x1, y1), (x2, y2) = pos[a], pos[b]
            x1, y1, y2 = x1 + W, y1 + H / 2, y2 + H / 2
            hot = a == culprit or a in im["already_affected"]
            m = (x1 + x2) / 2
            o.append(f"<path d='M{x1:.0f} {y1:.0f}C{m:.0f} {y1:.0f} {m:.0f} {y2:.0f} {x2:.0f} {y2:.0f}' fill='none' stroke='var({'--amber' if hot else '--mut'})' stroke-width='{2.5 if hot else 1.2}'/>")
    for n, (x, y) in pos.items():
        line, fill, label = look(n)
        name = n if len(n) <= 23 else n[:22] + "…"
        o.append(f"<g><title>{e(n)}: {label}</title><rect x='{x:.0f}' y='{y:.0f}' width='{W}' height='{H}' rx='9' fill='var(--card)'/>"
                 f"<rect x='{x:.0f}' y='{y:.0f}' width='{W}' height='{H}' rx='9' fill='{fill}' stroke='{line}' stroke-width='{2.5 if n == culprit else 1.5}'/>"
                 f"<text x='{x + 12:.0f}' y='{y + 23:.0f}' font-size='13' font-weight='600' fill='var(--ink)'>{e(name)}</text>"
                 f"<text x='{x + 12:.0f}' y='{y + 41:.0f}' font-size='12' fill='var(--mut)'>{label}</text></g>")
    return f"<div class='map'>{''.join(o)}</svg></div>"


def _draft(text):
    cls = lambda l: "com" if l.startswith(("#", "--")) else "add" if l[:1] == "+" else "del" if l[:1] == "-" else ""
    return "<pre class='draft'>" + "\n".join(f"<span class='{cls(l)}'>{e(l)}</span>" for l in text.rstrip().splitlines()) + "</pre>"


def _list(items, tag="ol"):
    return f"<{tag}>" + "".join(f"<li>{e(i)}</li>" for i in items) + f"</{tag}>"


STAMP = {"AWAITING_HUMAN_REVIEW": ("", "NOT APPLIED · WAITING FOR A PERSON"), "APPROVED_NOT_APPLIED": ("ok", "APPROVED · NOT APPLIED"),
         "MORE_EVIDENCE_REQUESTED": ("", "NOT APPLIED · MORE EVIDENCE REQUESTED"), "ESCALATED_NO_OPTIONS_LEFT": ("no", "REJECTED · NOT APPLIED"),
         "NO_ACTION_NEEDED": ("ok", "NO ACTION NEEDED")}
CAUSE = {"root": "Removes the cause", "contain": "Limits the harm only", "none": "Changes nothing"}


def render_order(p, dark=False):
    r, g, d, a = p["remediation"], p["gate"], p["diagnosis"], p["alert"]
    # evidence lives on the report page, so tags are plain labels here
    ev = lambda i: f"<span class='ev'>{e(i)}</span>" if i else ""
    k, stamp = STAMP[g["status"]]
    o = [f"<!DOCTYPE html><html lang='en'{' class=dark' if dark else ''}><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>Approval {e(p['incident'])}</title><style>{CSS}{EXTRA}</style>{JS}<main>"
         f"<div class='top'><div><div class='eyebrow'>⚖ DataCourt · approval package · case {e(p['incident'])} · version {r['revision']}</div>"
         f"<h1>{e(a['title'])}</h1></div><span class='stamp {k}'>{stamp}</span></div>"]
    x = r["packages"].get(r["recommended"])
    if not x:
        o.append(f"<section class='card'><h3>{'No option is left' if r['options'] else 'Nothing to approve'}</h3><p>{e(g['note'] if r['options'] else r['note'])}</p></section>")
    else:
        sev = SEVERITY.get(p["triage"]["severity"], (p["triage"]["severity"],))[0]
        found = d["verdict"] == "ROOT_CAUSE_FOUND"
        head = {"FIX": "Recommended fix", "CONTAIN_AND_ESCALATE": "Recommended: limit the harm and escalate", "COLLECT_EVIDENCE": "Recommended: evidence first, no fix yet"}[r["type"]]
        o.append(f"<section class='verdict'><div class='why'><h3>{head}</h3><p class='fix'>{e(x['title'])}</p><p>{e(x['why'])} {ev(x['evidence'])}</p></div>"
                 f"<div class='facts'><div><b>{'Cause found' if found else 'Best guess, not proven'}</b>{_signal(d['what'])}</div><div><b>Diagnosis confidence</b>{d['confidence']:.0%}</div>"
                 f"<div><b>Urgency</b>{e(p['triage']['severity'])} · {e(sev)}</div><div><b>Fix safety score</b>{x['score']} of 100</div>"
                 f"<div><b>Estimated time</b>about {x['impact']['minutes']} min</div></div></section>")
        if d["missing_evidence"]:
            o.append("<section class='card'><h3>Evidence that is missing</h3>" + _list(d["missing_evidence"], "ul") + "</section>")
        o.append("<h2>What a person would do</h2><section class='card'>" + _list(x["steps"]))
        if x["draft"]:
            pc = x["patch_check"]
            o.append(_draft(x["draft"]) + (f"<p class='small'><b>Draft check: {e(pc['result'])}.</b> {e(pc['detail'])} {ev(pc['evidence'])}</p>" if pc else ""))
        o.append("</section>")
        im = x["impact"]
        o.append("<h2>Impact</h2><section class='card'>" + lineage_map(p) + "<ul style='margin-top:14px'>"
                 + f"<li><b>If we wait:</b> {e(im['if_we_wait'])}</li>"
                 + (f"<li><b>The fix touches:</b> {e(', '.join(im['touches']))}</li>" if im["touches"] else "<li><b>The cause itself is not touched.</b></li>")
                 + (f"<li><b>Data to reprocess:</b> {e(', '.join(im['reprocess']))}, from {e(_short(im['reprocess_from']))} until {e(im['reprocess_to'])}</li>" if im["reprocess"] else "")
                 + f"<li><b>Time:</b> about {im['minutes']} minutes. {e(im['minutes_basis'])}</li></ul></section>")
        o.append("<h2>Risks</h2><section class='card scroll'><table><tr><th>What could go wrong</th><th>Likelihood</th><th>Impact</th><th>How to reduce it</th></tr>"
                 + "".join(f"<tr><td>{e(k['risk'])} {ev(k.get('evidence'))}</td><td class='lv {k['likelihood']}'>{k['likelihood']}</td><td class='lv {k['impact']}'>{k['impact']}</td><td>{e(k['mitigation'])}</td></tr>" for k in x["risks"])
                 + "</table></section>")
        v = x["validation"]
        row = lambda c: f"<tr><td>{'✓' if c['done'] else '☐'}</td><td>{e(c['check'])}</td><td>{e(c['pass_when'])} {ev(c['evidence'])}</td></tr>"
        o.append("<h2>How to check it worked</h2><section class='card scroll'>"
                 + ("<h3>Before release</h3><table>" + "".join(map(row, v["before"])) + "</table>" if v["before"] else "")
                 + "<h3>After release</h3><table>" + "".join(map(row, v["after"])) + f"</table><p class='small mut'>{e(v['limits_basis'])}</p></section>")
        b = x["rollback"]
        o.append("<h2>How to undo it</h2><section class='card'><h3>Undo if any of these happen</h3>" + _list(b["triggers"], "ul") + "<h3>Steps</h3>" + _list(b["steps"])
                 + (_draft(b["draft"]) if b["draft"] else "") + (f"<div class='missing'><strong>What cannot be undone:</strong> {e(b['point_of_no_return'])}</div>" if b["point_of_no_return"] else "") + "</section>")
    if r["options"]:
        o.append("<h2>Every option that stood trial</h2>" + _hint("Points: removes the cause (45), can be undone (25), small scope (20), sure diagnosis (10), minus 5 for each point of objection. It is a rule-based score, not a probability.")
                 + "<section class='card scroll'><table><tr><th>Option</th><th>Effect</th><th>Score</th><th>Strongest objections</th></tr>")
        for q in r["options"]:
            state = " <b>(recommended)</b>" if q["id"] == r["recommended"] else " <b>(rejected)</b>" if q["id"] in r["rejected"] else ""
            obj = "<br>".join(f"{e(z['text'])} {ev(z['evidence'])}" for z in sorted(q["objections"], key=lambda z: -z["severity"])[:3]) or "none"
            o.append(f"<tr{' class=pick' if q['id'] == r['recommended'] else ''}><td>{e(q['id'])} · {e(q['title'])}{state}</td><td>{CAUSE[q['cause']]}</td><td><b>{q['score']}</b></td><td>{obj}</td></tr>")
        o.append("</table></section>")
    if g["decisions"]:
        o.append("<h2>Decisions</h2><section class='card scroll'><table><tr><th>When (UTC)</th><th>Who</th><th>Decision</th><th>Reason</th><th>Record</th></tr>" + "".join(
            f"<tr><td>{e(_short(c['at']))}</td><td>{e(c['by'])}</td><td>{e(c['action'])} {e(c['option'])}, version {c['revision']}</td><td>{e(c['reason'])}</td><td><code>{e(c['hash'][:12])}</code></td></tr>" for c in g["decisions"]) + "</table>"
            + ("<h3>Next checks</h3>" + _list(g["next_checks"], "ul") if g.get("next_checks") else "") + "</section>")
    o.append(f"<footer><strong>🔐 {e(g['note'])}</strong>" + (f"<br>Package fingerprint <code>{e(g['fingerprint'])}</code>. An approval counts only for this exact version." if g["fingerprint"] else "")
             + "<br><span class='mut'>Evidence tags such as E9 refer to the records in the diagnosis report.</span></footer></main></html>")
    return "".join(o)
