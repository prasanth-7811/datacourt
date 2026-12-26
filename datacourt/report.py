"""Human-readable view of a diagnosis package: one self-contained HTML page."""
import html
import json
import re

CSS = """
:root{--ink:#16141d;--mut:#6b6677;--line:#e6e3ec;--bg:#f4f3f7;--card:#fff;--soft:#faf9fc;
--red:#b42339;--red-bg:#fdecef;--green:#1d7a52;--green-bg:#e7f5ee;--amber:#9a6200;--amber-bg:#fdf3e1;
--accent:#4b2e83;--accent-bg:#efeaf8}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 "Segoe UI",system-ui,-apple-system,sans-serif}
main{max-width:1040px;margin:auto;padding:28px 20px 72px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.ev{display:inline-block;font:600 11px/1.6 ui-monospace,Consolas,monospace;padding:0 6px;border-radius:5px;background:var(--accent-bg);color:var(--accent);vertical-align:1px}
.ev:hover{text-decoration:none;background:var(--accent);color:#fff}
.mut{color:var(--mut)}.small{font-size:13px}
.eyebrow{font-size:13px;color:var(--mut);letter-spacing:.02em}
h1{font:700 28px/1.25 Georgia,Cambria,serif;margin:6px 0 20px}
h2{font:700 13px/1 "Segoe UI",system-ui,sans-serif;text-transform:uppercase;letter-spacing:.08em;color:var(--mut);margin:36px 0 12px;display:flex;align-items:center;gap:10px}
h2:after{content:"";flex:1;height:1px;background:var(--line)}
h2 .n{background:var(--line);color:var(--ink);border-radius:99px;padding:3px 8px;font-size:11px;letter-spacing:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:10px 0;box-shadow:0 1px 2px rgba(20,10,40,.04)}
/* verdict */
.verdict{border-radius:16px;overflow:hidden;border:1px solid var(--line);background:var(--card);box-shadow:0 4px 18px rgba(20,10,40,.06)}
.vhead{display:flex;gap:24px;align-items:center;padding:22px 24px;flex-wrap:wrap}
.vhead.found{background:linear-gradient(135deg,var(--card) 40%,var(--red-bg))}
.vhead.unsure{background:linear-gradient(135deg,var(--card) 40%,var(--amber-bg))}
.vhead.clear{background:linear-gradient(135deg,var(--card) 40%,var(--green-bg))}
.ring{--c:var(--red);width:112px;height:112px;border-radius:50%;flex:none;display:grid;place-items:center;
background:conic-gradient(var(--c) calc(var(--p)*1%),var(--line) 0)}
.ring>div{width:88px;height:88px;border-radius:50%;background:var(--card);display:grid;place-items:center;text-align:center}
.ring b{font:700 26px/1 Georgia,serif}.ring span{font-size:10px;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}
.vtext{flex:1;min-width:260px}
.vtext .what{font:600 19px/1.4 Georgia,Cambria,serif;margin:8px 0 0}
.tag{display:inline-block;padding:3px 11px;border-radius:99px;font-size:12px;font-weight:700;letter-spacing:.04em;color:#fff;background:var(--mut)}
.convicted,.found .tag.v{background:var(--red)}.cleared{background:var(--green)}.unproven{background:var(--amber)}
.sev{background:#1e1b2e}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));border-top:1px solid var(--line)}
.facts div{padding:14px 24px;border-right:1px solid var(--line);border-bottom:1px solid var(--line)}
.facts b{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--mut);margin-bottom:3px;font-weight:600}
.why{padding:18px 24px 20px}
.why h3{margin:0 0 8px;font-size:14px}
.why ol{margin:0;padding-left:20px}.why li{margin:4px 0}
.missing{margin-top:14px;padding:12px 14px;border-radius:10px;background:var(--amber-bg);border:1px solid var(--amber)}
.missing ul{margin:6px 0 0;padding-left:20px}
/* chain */
.chain{display:flex;flex-wrap:wrap;align-items:stretch;gap:0}
.step{flex:1 1 200px;display:flex;align-items:stretch}
.step .box{flex:1;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;position:relative}
.step:first-child .box{border:2px solid var(--red);background:linear-gradient(var(--card),var(--red-bg))}
.step .box .lbl{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.07em;color:var(--mut)}
.step:first-child .box .lbl{color:var(--red)}
.step .box strong{display:block;font-size:16px;margin:2px 0}
.arrow{flex:none;width:30px;display:grid;place-items:center;color:var(--mut);font-size:20px}
/* suspects */
.sus{display:grid;grid-template-columns:1fr auto;gap:6px 16px;align-items:start}
.sus .title{font-weight:600;font-size:15px}
.bar{height:6px;border-radius:99px;background:var(--line);overflow:hidden;margin-top:10px;grid-column:1/-1}
.bar i{display:block;height:100%;border-radius:99px}
.pct{font:700 22px/1 Georgia,serif;text-align:right}
.score{display:flex;gap:6px;flex-wrap:wrap;margin-top:4px}
.pill{font-size:12px;padding:1px 8px;border-radius:99px;background:var(--soft);border:1px solid var(--line)}
.sides{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;margin-top:14px}
.side{border-radius:10px;padding:10px 14px;background:var(--soft);border:1px solid var(--line)}
.side h4{margin:0 0 4px;font-size:12px;text-transform:uppercase;letter-spacing:.07em}
.side.for h4{color:var(--red)}.side.against h4{color:var(--green)}
.side ul{margin:0;padding-left:18px}.side li{margin:6px 0}
q{display:block;font-size:13px;color:var(--mut);font-style:italic;margin-top:2px}
q:before,q:after{content:none}
.card.convicted-c{border-left:4px solid var(--red)}.card.cleared-c{border-left:4px solid var(--green)}.card.unproven-c{border-left:4px solid var(--amber)}
details.sus-more>summary{cursor:pointer;font-size:13px;color:var(--accent);margin-top:10px;list-style:none}
details.sus-more>summary::-webkit-details-marker{display:none}
details.sus-more[open]>summary .o{display:none}details.sus-more:not([open])>summary .c{display:none}
/* stats */
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.stat b{display:block;font-size:11px;text-transform:uppercase;letter-spacing:.07em;color:var(--mut);font-weight:600}
.stat .v{font-size:17px;font-weight:600;margin-top:2px;overflow-wrap:anywhere}
.bad{color:var(--red)}.good{color:var(--green)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.chip{font-size:12px;padding:2px 9px;border-radius:99px;background:var(--accent-bg);color:var(--accent)}
/* timeline */
.tl{list-style:none;margin:0;padding:0 0 0 4px}
.tl li{position:relative;padding:0 0 14px 22px;border-left:2px solid var(--line)}
.tl li:last-child{border-left-color:transparent}
.tl li:before{content:"";position:absolute;left:-7px;top:4px;width:12px;height:12px;border-radius:50%;background:var(--card);border:2px solid var(--accent)}
.tl .t{font:600 12px ui-monospace,Consolas,monospace;color:var(--mut)}
.tl .c{font-size:12px;font-weight:700;padding:0 7px;border-radius:5px;background:var(--soft);border:1px solid var(--line);margin-left:6px}
/* security */
.sec{border-color:var(--amber);background:linear-gradient(var(--card),var(--amber-bg))}
/* evidence */
details.evi{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:6px 0;padding:0}
details.evi>summary{cursor:pointer;padding:10px 14px;font-size:13px;display:flex;gap:10px;align-items:center}
details.evi[open]{box-shadow:0 0 0 2px var(--accent-bg)}
details.evi pre{margin:0;padding:12px 14px;border-top:1px solid var(--line);background:var(--soft);white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.5 ui-monospace,Consolas,monospace;max-height:380px;overflow:auto}
.args{color:var(--mut);font-family:ui-monospace,Consolas,monospace;font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
footer{margin-top:36px;padding:16px 20px;border-radius:12px;background:var(--accent-bg);color:var(--accent);font-size:13px}
footer .mut{color:var(--accent);opacity:.8}
.hint{margin:-4px 0 12px;color:var(--mut);font-size:14px;max-width:760px}
.plain{border-radius:16px;padding:18px 24px;margin:0 0 14px;border:1px solid var(--line);background:var(--card);font-size:16px}
.plain.p-bad{border-left:5px solid var(--red)}.plain.p-unsure{border-left:5px solid var(--amber)}.plain.p-ok{border-left:5px solid var(--green)}
.plain h3{margin:0 0 8px;font:700 18px/1.3 Georgia,Cambria,serif}
.plain ul{list-style:none;margin:0;padding:0}.plain li{padding:7px 0;border-bottom:1px dashed var(--line)}.plain li:last-child{border:0}
.guide{background:var(--accent-bg);border-radius:12px;margin:0 0 6px}
.guide>summary{cursor:pointer;padding:11px 16px;font-weight:600;color:var(--accent)}
.gbody{padding:0 18px 14px;font-size:14px}.gbody dl{display:grid;grid-template-columns:200px 1fr;gap:6px 16px;margin:10px 0 0}
.gbody dt{font-weight:700}.gbody dd{margin:0}
@media(max-width:640px){.gbody dl{grid-template-columns:1fr}}
/* ---------- motion and depth ---------- */
@property --a{syntax:"<number>";inherits:false;initial-value:0}
.ring{--a:var(--p);background:conic-gradient(var(--c) calc(var(--a)*1%),var(--line) 0);animation:fill 1.4s cubic-bezier(.2,.8,.2,1) both;
 box-shadow:0 10px 24px -8px rgba(75,46,131,.35),inset 0 2px 4px rgba(255,255,255,.6)}
@keyframes fill{from{--a:0}}
body{background:radial-gradient(900px 600px at 10% -10%,#e9defc,transparent 60%),radial-gradient(800px 600px at 110% 20%,#fbe3f2,transparent 60%),var(--bg);background-attachment:fixed}
html.dark{--ink:#e2e8f0;--mut:#94a3b8;--line:#1e293b;--bg:transparent;--card:#0e1422;--soft:#121a2c;
 --red:#ff4d6d;--red-bg:rgba(255,77,109,.13);--green:#34d399;--green-bg:rgba(52,211,153,.12);--amber:#fbbf24;--amber-bg:rgba(251,191,36,.10);
 --accent:#22d3ee;--accent-bg:rgba(34,211,238,.12);color-scheme:dark}
html.embedded body{background:transparent}
html.dark.embedded{color-scheme:normal}  /* a different scheme from the host page would paint an opaque backdrop */
html.dark .sev{background:#1e293b;border:1px solid #334155}
html.dark h1{background:linear-gradient(90deg,#fff,#a5f3fc);-webkit-background-clip:text;background-clip:text;color:transparent}
html.dark .ring{box-shadow:0 0 30px -6px var(--c)}
html.dark .verdict,html.dark .card,html.dark .plain,html.dark .stat{box-shadow:0 10px 30px -16px rgba(0,0,0,.8)}
html.dark .step:first-child .box{box-shadow:0 0 24px -8px var(--red)}
html.embedded .card,html.embedded .verdict,html.embedded .stat,html.embedded .plain,html.embedded details.evi{background-color:rgba(255,255,255,.86);backdrop-filter:blur(12px)}
html.dark.embedded .card,html.dark.embedded .verdict,html.dark.embedded .stat,html.dark.embedded .plain,html.dark.embedded details.evi{background-color:rgba(14,20,34,.85)}
.rise{opacity:0;translate:0 18px;transition:opacity .6s ease,translate .6s cubic-bezier(.2,.8,.2,1),transform .18s ease-out,box-shadow .3s}
.rise.in{opacity:1;translate:none}
.verdict .pct,.pct{text-shadow:0 2px 6px rgba(0,0,0,.08)}
.bar i{animation:grow 1.2s cubic-bezier(.2,.8,.2,1) both;transform-origin:left}
@keyframes grow{from{transform:scaleX(0)}}
.tag{box-shadow:0 2px 6px -1px rgba(0,0,0,.2)}
@media (prefers-reduced-motion:reduce){.ring,.bar i{animation:none}.rise{opacity:1;translate:none;transition:none}}
"""
JS = """<script>
function ev(id){var d=document.getElementById(id);if(d){d.open=true;d.scrollIntoView({behavior:'smooth',block:'center'})}return false}
if(window.self!==window.top)document.documentElement.classList.add('embedded');
document.addEventListener('DOMContentLoaded',function(){
 var still=matchMedia('(prefers-reduced-motion: reduce)').matches;
 document.querySelectorAll('main>section,main>h2,main>.card,main>.chain,main>.stats,main>.guide,main>footer').forEach(function(el,i){
  if(still)return;el.classList.add('rise');el.style.transitionDelay=Math.min(i*60,600)+'ms'});
 if(!still){var io=new IntersectionObserver(function(es){es.forEach(function(x){if(x.isIntersecting){x.target.classList.add('in');io.unobserve(x.target)}})},{threshold:.08});
  document.querySelectorAll('.rise').forEach(function(el){io.observe(el)});
  setTimeout(function(){document.querySelectorAll('.rise').forEach(function(el){el.classList.add('in')})},2500);}
});
</script>"""

e = lambda x: html.escape(str(x))
link = lambda i: f'<a class="ev" href="#{e(i)}" onclick="return ev(\'{e(i)}\')" title="Open evidence {e(i)}">{e(i)}</a>' if i else ""
COLOR = {"convicted": "var(--red)", "cleared": "#9b97a6", "unproven": "var(--amber)"}
LABEL = {"convicted": "The cause", "cleared": "Ruled out", "unproven": "Not proven"}

# What each failure class means, for someone who does not work with data pipelines.
PLAIN = {
    "pipeline_failure": "a scheduled data job got stuck or failed, so fresh data stopped flowing to the reports that depend on it",
    "schema_change": "the shape of incoming data changed (for example a column was renamed or removed), so the next step could not read it correctly",
    "sql_transformation": "a calculation step that cleans or combines the data has an error, so it produced wrong or missing numbers",
    "gcp_service": "a cloud service the platform relies on was slow, down or set up wrongly",
    "auth_connectivity": "a system lost permission or could not connect to another system, like a password or access key that stopped working",
    "infra_config": "a change to the servers or their settings left a job without enough resources or with the wrong settings",
    "api_dependency": "an outside service the platform calls failed, slowed down or started refusing requests",
    "data_quality": "the source sent data that was unusual or broken, even though the systems themselves worked",
    "code_defect": "a bug in the program code produced the wrong result",
    "unknown": "something went wrong that does not match any of the known problem types",
}
SEVERITY = {
    "SEV-1": ("Critical", "Important business data is affected and it is already late. Needs attention now."),
    "SEV-2": ("High", "A real problem that affects important data. Should be fixed soon."),
    "SEV-3": ("Medium", "A real problem with limited impact."),
    "SEV-4": ("Low", "Minor. Can wait for normal working hours."),
    "none": ("None", "Not a real problem, so no action is needed."),
}
METRIC = {"rows_out": "rows produced", "row_count": "number of rows", "freshness_minutes": "data age (minutes)",
          "null_rate": "share of empty values", "error_rate": "error rate", "latency_ms": "response time (ms)",
          "duration_s": "run time (seconds)", "duplicate_rate": "share of duplicate rows",
          "http_429_rate": "rate of 'too many requests' errors", "slot_utilization_pct": "computing capacity used (%)",
          "rows_on_previous_day_pct": "share of rows dated the day before (%)", "revenue": "revenue"}


def _refs(text):
    """Escape text, then turn [E12] or (E12) references into evidence links."""
    return re.sub(r"[\[(](E\d+)[\])]", lambda m: link(m.group(1)), e(text))


def _short(ts):
    return str(ts or "").replace("T", " ")[:16]


def _num(s):
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


MOVED = re.compile(r"(\S+) moved (\S+) -> (\S+?)(?=[\s;,]|$)")


def _moved(m):
    name, a, b = m.groups()
    x, y = _num(a), _num(b)
    label = e(METRIC.get(name, name.replace("_", " ")))
    if x is not None and y == 0:
        return f"<strong>{label}</strong> dropped to zero, from {e(a)}"
    verb = "changed" if x is None or y is None else "fell" if y < x else "rose"
    return f"<strong>{label}</strong> {verb} from {e(a)} to {e(b)}"


def _signal(text):
    """'rows_out moved 897.58 -> 0' becomes 'rows produced dropped to zero, from 897.58'. Returns escaped HTML."""
    text, out, last = str(text), [], 0
    for m in MOVED.finditer(text):
        out += [e(text[last:m.start()]), _moved(m)]
        last = m.end()
    return "".join(out) + e(text[last:])


def _kind(d):
    return "Unknown type (no known pattern matched)" if d["failure_class"] == "unknown" else d["failure_class_name"]


def _hint(text):
    return f"<p class='hint'>{text}</p>"


def _sure(c):
    return "very likely" if c >= .8 else "likely" if c >= .6 else "possible, but not proven"


def _plain(p, t, d):
    """The whole case in everyday words, before any detail."""
    a, sev = p["alert"], SEVERITY.get(t["severity"], (t["severity"], ""))
    if not d:
        return ("<section class='plain p-ok'><h3>In plain words</h3><ul>"
                f"<li><b>What you saw:</b> an alert said “{e(a['title'])}”.</li>"
                f"<li><b>What we found:</b> the numbers did change, but for a normal, expected reason. {_refs(t['reason'])}</li>"
                "<li><b>What to do:</b> nothing. This is a false alarm, and nothing is broken.</li></ul></section>")
    found = d["verdict"] == "ROOT_CAUSE_FOUND"
    sus = p["suspects"]
    out = sum(s["status"] == "cleared" for s in sus)
    reach = t["blast_radius"]
    pct = round(d["confidence"] * 100)
    li = [f"<li><b>What you saw:</b> an alert said “{e(a['title'])}” at {e(_short(a['fired_at']))}.</li>"]
    if found:
        li.append(f"<li><b>What caused it:</b> the problem started earlier, in <b>{e(d['where'])}</b>, at {e(_short(d['when']))}. "
                  f"In simple terms, {e(PLAIN.get(d['failure_class'], d['failure_class_name'].lower()))}.</li>")
    else:
        li.append(f"<li><b>What caused it:</b> we <b>could not prove</b> the cause. Our best guess is <b>{e(d['where'])}</b>, "
                  f"but the evidence is not strong enough to be sure.</li>")
    if reach:
        li.append(f"<li><b>What else is affected:</b> {len(reach)} thing{'s' if len(reach) != 1 else ''} that use{'' if len(reach) != 1 else 's'} "
                  f"this data: {e(', '.join(reach))}.</li>")
    li.append(f"<li><b>How sure we are:</b> {pct}%, so it is {_sure(d['confidence'])}. We looked at {len(sus)} possible cause{'s' if len(sus) != 1 else ''} "
              f"and ruled out {out}.</li>")
    li.append(f"<li><b>How urgent:</b> {e(sev[0])}. {e(sev[1])}</li>")
    if found:
        li.append(f"<li><b>What to do next:</b> ask the team that owns <b>{e(d['where'])}</b> to check it, using the reasons below. "
                  "The recommended fix is on the approval page. DataCourt did not change anything.</li>")
    else:
        li.append("<li><b>What to do next:</b> collect the missing information listed below, then run the case again. "
                  "DataCourt did not change or fix anything.</li>")
    return f"<section class='plain {'p-bad' if found else 'p-unsure'}'><h3>In plain words</h3><ul>{''.join(li)}</ul></section>"


GUIDE = """<details class='guide'><summary>📖 How to read this report</summary><div class='gbody'>
<p>DataCourt works like a small court. When an alert fires, it lists every <b>possible cause</b> (a “suspect”). One helper, the
<b>Detective</b>, collects reasons to blame each one. Another, the <b>Defender</b>, looks for reasons each one is innocent.
A <b>Judge</b> then counts only reasons backed by real records, such as logs, measurements or change history.</p>
<dl>
<dt>Confidence</dt><dd>How sure the Judge is, from 0 to 100%. It needs at least 60% to name a cause. Below that the case is “inconclusive”.</dd>
<dt>Component</dt><dd>One part of the data system: a data source, a processing step, a table or a dashboard. Names look like <code>stg_trips</code>.</dd>
<dt>Upstream / downstream</dt><dd>Data flows like water. A problem upstream (early) flows down to everything that uses that data later.</dd>
<dt>Symptom vs cause</dt><dd>The symptom is what people noticed, like a stale dashboard. The cause is where it really went wrong, often several steps earlier.</dd>
<dt>Severity (SEV-1 to SEV-4)</dt><dd>How urgent. SEV-1 is critical, SEV-4 is minor.</dd>
<dt>SLA</dt><dd>The promised time limit for data to be ready. “Breached” means the data was later than promised.</dd>
<dt>Evidence tags like <span class='ev'>E9</span></dt><dd>Each one points to a real record DataCourt looked at. Click it to see the record at the bottom of the page.</dd>
</dl></div></details>"""


def _verdict(p, t, d):
    if not d:
        return (f"<section class='verdict'><div class='vhead clear'><div class='vtext'><span class='tag cleared'>FALSE ALARM</span>"
                f"<p class='what'>Nothing is broken</p><p class='mut'>{_refs(t['reason'])}</p></div></div></section>")
    found = d["verdict"] == "ROOT_CAUSE_FOUND"
    pct = round(d["confidence"] * 100)
    sev = SEVERITY.get(t["severity"], (t["severity"], ""))[0]
    o = [f"<section class='verdict'><div class='vhead {'found' if found else 'unsure'}'>"
         f"<div class='ring' style='--p:{pct};--c:{'var(--red)' if found else 'var(--amber)'}'><div><div><b>{pct}%</b><br><span>sure</span></div></div></div>"
         f"<div class='vtext'><span class='tag {'convicted' if found else 'unproven'}'>{'CAUSE FOUND' if found else 'NOT PROVEN YET'}</span> "
         f"<span class='tag sev' title='Urgency'>{e(t['severity'])} · {e(sev)}</span>"
         f"<p class='what'>{_signal(d['what'])}</p>" + ("" if found else "<p class='mut small'>The percentage is for the best guess. It was not enough to name a cause.</p>") + "</div></div>"
         f"<div class='facts'><div><b>Where it went wrong</b>{e(d['where'])}</div><div><b>When it started</b>{e(_short(d['when']))}</div>"
         f"<div><b>Type of problem</b>{e(_kind(d))}</div><div><b>What people noticed</b>{e(d['symptom'])}</div></div><div class='why'>"]
    if found:
        reasons = [r for r in d["why"].split("; ") if r.strip()]
        o.append("<h3>Why we think so</h3><ol>" + "".join(f"<li>{_refs(r)}</li>" for r in reasons) + "</ol>")
    else:
        o.append(f"<h3>Why we can't be sure</h3><p style='margin:0'>{_refs(d['inconclusive_reason'])}</p>")
    if d["missing_evidence"]:
        o.append("<div class='missing'><strong>What we would need to be sure</strong><ul>" + "".join(f"<li>{e(m)}</li>" for m in d["missing_evidence"]) + "</ul></div>")
    o.append("</div></section>")
    return "".join(o)


def _chain(chain):
    steps = []
    for n, c in enumerate(chain):
        lbl = "Step 1 · Started here" if n == 0 else f"Step {n + 1} · Then affected"
        arrow = "<div class='arrow'>&rarr;</div>" if n else ""
        steps.append(f"<div class='step'>{arrow}<div class='box'><span class='lbl'>{lbl}</span>"
                     f"<strong>{e(c['component'])}</strong><span class='mut small'>{e(_short(c['first_anomaly']))}</span>"
                     f"<div class='small' style='margin-top:6px'>{_signal(c['signal'])} {link(c['evidence'])}</div></div></div>")
    return ("<h2>How the problem spread</h2>"
            + _hint("Data flows from left to right. The first box is where the trouble began. Each later box uses data from the one before, so it broke too.")
            + f"<div class='chain'>{''.join(steps)}</div>")


def _suspect(s, open_):
    st = s["status"]
    pct = round(s["confidence"] * 100)
    sc = s["score"]
    o = [f"<div class='card {e(st)}-c'><div class='sus'><div><span class='tag {e(st)}'>{e(LABEL.get(st, st).upper())}</span> "
         f"<span class='mut small'>{e(s['id'])}</span><div class='title' style='margin-top:6px'>{_signal(s['statement'])}</div>"
         f"<div class='score'><span class='pill' title='Weight of the reasons to blame it'>Reasons to blame: {sc['for']:g}</span>"
         f"<span class='pill' title='Weight of the reasons it is innocent'>Reasons it's innocent: {sc['against']:g}</span>"
         f"<span class='pill' title='Checks that could not be done'>Missing info: {sc['missing']:g}</span></div></div>"
         f"<div class='pct' style='color:{COLOR.get(st, 'var(--mut)')}'>{pct}%</div>"
         f"<div class='bar'><i style='width:{pct}%;background:{COLOR.get(st, 'var(--mut)')}'></i></div></div>"]
    sides = []
    for stance, head in (("for", "🕵️ Why it could be the cause"), ("against", "🛡️ Why it might be innocent")):
        cl = [c for c in s["claims"] if c["stance"] == stance]
        if cl:
            sides.append(f"<div class='side {stance}'><h4>{head}</h4><ul>" + "".join(
                f"<li>{_signal(c['text'])} {link(c['evidence'])}" + (f"<q>Record says: “{e(c['quote'])}”</q>" if c.get("quote") else "") + "</li>" for c in cl) + "</ul></div>")
    if sides:
        o.append(f"<details class='sus-more'{' open' if open_ else ''}><summary><span class='o'>Show the reasons ▾</span><span class='c'>Hide the reasons ▴</span></summary>"
                 f"<div class='sides'>{''.join(sides)}</div></details>")
    o.append("</div>")
    return "".join(o)


def render(p, dark=False):
    """dark=True gives the dark palette, used when the page sits inside the dark dashboard."""
    t, d, a = p["triage"], p["diagnosis"], p["alert"]
    cls = " class='dark'" if dark else ""
    o = [f"<!DOCTYPE html><html lang='en'{cls}><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>DataCourt {e(p['incident'])}</title><style>{CSS}</style>{JS}<main>",
         f"<div class='eyebrow'>⚖ DataCourt · case {e(p['incident'])} · alert fired {e(_short(a['fired_at']))}</div><h1>{e(a['title'])}</h1>",
         _plain(p, t, d), GUIDE, "<h2>The verdict</h2>", _verdict(p, t, d)]
    if d:
        if p["causal_chain"]:
            o.append(_chain(p["causal_chain"]))
        order = {"convicted": 0, "unproven": 1, "cleared": 2}
        sus = sorted(p["suspects"], key=lambda s: (order.get(s["status"], 3), -s["confidence"]))
        o.append(f"<h2>Every possible cause we checked <span class='n'>{len(sus)}</span></h2>"
                 + _hint("Each card is one possible cause. The Detective gave reasons to blame it, and the Defender gave reasons it is innocent. "
                         "The bar shows how convinced the Judge was. Only one can be named the cause, and only if it reaches 60%."))
        o.extend(_suspect(s, n == 0) for n, s in enumerate(sus))
    sec = p["security"]
    if sec["injection_attempts"] or sec["masked_values"] or sec["blocked_tool_calls"]:
        o.append("<h2>Safety checks</h2>" + _hint("DataCourt protects itself and your data while it investigates.") + "<div class='card sec'>")
        for f in sec["injection_attempts"]:
            o.append(f"<p><strong>⚠ Hidden instruction ignored</strong> in {e(f['where'])}: a record tried to tell the AI what to conclude: “{e(f['text'])}”<br>"
                     f"<span class='mut small'>{e(f['action'])}</span></p>")
        if sec["masked_values"]:
            o.append("<p>🔒 Private data hidden before analysis (passwords, emails and similar): "
                     + ", ".join(f"{v} × {e(k)}" for k, v in sec["masked_values"].items()) + "</p>")
        if sec["blocked_tool_calls"]:
            o.append(f"<p>⛔ Actions blocked because they were not allowed: {len(sec['blocked_tool_calls'])}</p>")
        o.append("</div>")
    b = t["severity_basis"]
    sla = b["sla_breached"]
    sev = SEVERITY.get(t["severity"], (t["severity"], ""))
    chips = lambda xs: "<div class='chips'>" + "".join(f"<span class='chip'>{e(x)}</span>" for x in xs) + "</div>" if xs else "<div class='v'>none</div>"
    o.append("<h2>How serious is it?</h2>" + _hint(e(sev[1])) + "<div class='stats'>"
             f"<div class='stat'><b>Urgency</b><div class='v'>{e(t['severity'])} · {e(sev[0])}</div></div>"
             f"<div class='stat'><b>Where trouble began</b><div class='v'>{e(t['first_affected_component'] or '—')}</div></div>"
             f"<div class='stat'><b>Time until the alert</b><div class='v'>{b['minutes_from_onset_to_alert']} min</div>"
             f"<span class='small {'bad' if sla else 'good'}'>{'Later than promised (SLA breached)' if sla else 'Within the promised time (SLA met)'}</span></div>"
             f"<div class='stat'><b>Also affected</b>{chips(t['blast_radius'])}</div>"
             f"<div class='stat'><b>Alerts about this same problem</b>{chips(t['grouped_alerts'])}</div>"
             f"<div class='stat'><b>Unrelated alerts</b>{chips(t['separate_alerts'])}</div></div>")
    o.append(f"<h2>What happened, in order <span class='n'>{len(p['timeline'])}</span></h2>"
             + _hint("Every event DataCourt found, from earliest to latest. The alert usually comes last, long after the problem began.")
             + "<div class='card'><ul class='tl'>" + "".join(
        f"<li><span class='t'>{e(_short(r['ts']))}</span><span class='c'>{e(r['component'])}</span><div>{_signal(r['event'])} {link(r.get('evidence'))}</div></li>"
        for r in p["timeline"]) + "</ul></div>")
    o.append(f"<h2>Raw evidence, for engineers <span class='n'>{len(p['evidence'])}</span></h2>"
             + _hint(f"These are the records DataCourt read, exactly as it saw them. Every tag in this report, such as {link(next(iter(p['evidence']), ''))}, opens one of them. You can skip this section.")
             + "".join(
        f"<details class='evi' id='{e(i)}'><summary><span class='ev'>{e(i)}</span><strong>{e(v['tool'])}</strong><span class='args'>{e(json.dumps(v['args']) if v['args'] else '')}</span></summary>"
        f"<pre>{e(json.dumps(v['result'], indent=1, ensure_ascii=False)[:5000])}</pre></details>"
        for i, v in p["evidence"].items()))
    u = p["usage"]
    o.append(f"<footer><strong>🔐 {e(p['gate']['note'])}</strong> A person needs to review this before anything is fixed "
             f"(status: {e(p['gate']['status'].replace('_', ' ').lower())}).<br>"
             f"<span class='mut'>{'Worked offline with built-in rules, no AI model' if u['mode'] == 'offline' else 'AI model: ' + e(u['model'])} · "
             f"{u['llm_calls']} AI calls · {u['tool_calls']} records checked · {u['seconds']} s</span>{''.join('<br>⚠ ' + e(w) for w in p['warnings'])}</footer></main></html>")
    return "".join(o)
