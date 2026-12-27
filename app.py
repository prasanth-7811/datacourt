"""DataCourt dashboard. Run: streamlit run app.py"""
import html
import json
import time
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit import config

from datacourt.cli import load_env, replay, save
from datacourt.gate import WAITING, GateError, decide
from datacourt.llm import LLM, LLMError
from datacourt.order import render_order
from datacourt.pipeline import investigate
from datacourt.process import AGENTS, steps, summary
from datacourt.report import render
from datacourt.trick import EXAMPLES, attack

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="DataCourt", page_icon="⚖️", layout="wide")
load_env()

# Streamlit's own widgets follow these themes; the page styling below follows the same switch.
THEMES = {
    "dark": {"base": "dark", "primaryColor": "#22d3ee", "backgroundColor": "#07090f", "secondaryBackgroundColor": "#111827",
             "textColor": "#e2e8f0", "borderColor": "#1f2937"},
    "light": {"base": "light", "primaryColor": "#0891b2", "backgroundColor": "#f5f7fb", "secondaryBackgroundColor": "#ffffff",
              "textColor": "#0f172a", "borderColor": "#e2e8f0"},
}
PALETTE = {
    "dark": """--page:#07090f;--bg-top:#0d1424;--b1:#0891b2;--b2:#7c3aed;--b3:#2563eb;--blob:.35;--spot:.18;
--side:rgba(12,16,28,.72);--side-line:rgba(34,211,238,.12);--card:rgba(15,21,36,.72);--line:rgba(148,163,184,.15);
--ink:#f1f5f9;--mut:#94a3b8;--soft:#64748b;--hero:radial-gradient(120% 140% at 85% 50%,#0f2a3d 0%,#0a1220 55%,#05070d 100%);
--hero-line:rgba(34,211,238,.18);--hero-ink:#cbd5e1;--title:linear-gradient(90deg,#fff 0%,#a5f3fc 55%,#c4b5fd 100%);--accent:#22d3ee;--accent2:#8b5cf6;
--ic:linear-gradient(135deg,rgba(34,211,238,.16),rgba(139,92,246,.16));--shadow:rgba(0,0,0,.6);
--find:#ff6b81;--ok:#34d399;--info:#93c5fd;--track:rgba(148,163,184,.15)""",
    "light": """--page:#f5f7fb;--bg-top:#eef6fb;--b1:#67e8f9;--b2:#c4b5fd;--b3:#93c5fd;--blob:.45;--spot:.20;
--side:rgba(255,255,255,.78);--side-line:rgba(15,23,42,.08);--card:rgba(255,255,255,.82);--line:rgba(15,23,42,.09);
--ink:#0f172a;--mut:#475569;--soft:#64748b;--hero:linear-gradient(120deg,#0e7490 0%,#0891b2 45%,#7c3aed 100%);
--hero-line:rgba(255,255,255,.25);--hero-ink:#ecfeff;--title:linear-gradient(90deg,#fff 0%,#ecfeff 60%,#ede9fe 100%);--accent:#0891b2;--accent2:#7c3aed;
--ic:linear-gradient(135deg,#ecfeff,#f5f3ff);--shadow:rgba(15,23,42,.14);
--find:#e11d48;--ok:#059669;--info:#2563eb;--track:rgba(15,23,42,.08)""",
}

with st.sidebar:
    dark = st.toggle("🌙 Dark mode", value=config.get_option("theme.base") != "light", key="dark",
                     help="Switch between a dark and a bright look.")
mode = "dark" if dark else "light"
if config.get_option("theme.base") != mode:
    for k, v in THEMES[mode].items():
        config.set_option(f"theme.{k}", v)
    st.rerun()

FX = """<style>
:root{%s}
html{background:var(--page)}body{background:transparent!important}
.stApp,[data-testid=stAppViewContainer],[data-testid=stMain],[data-testid=stHeader],[data-testid=stBottom]>div{background:transparent!important}
#dc-bg{position:fixed;inset:0;z-index:-1;pointer-events:none;overflow:hidden;background:radial-gradient(120%% 90%% at 50%% 0%%,var(--bg-top) 0%%,var(--page) 60%%)}
#dc-bg i{position:absolute;border-radius:50%%;filter:blur(90px);opacity:var(--blob);will-change:transform}
#dc-bg .b1{width:44vw;height:44vw;left:-10vw;top:-12vw;background:var(--b1);animation:dcf1 22s ease-in-out infinite alternate}
#dc-bg .b2{width:40vw;height:40vw;right:-12vw;top:8vh;background:var(--b2);animation:dcf2 26s ease-in-out infinite alternate}
#dc-bg .b3{width:36vw;height:36vw;left:28vw;bottom:-20vw;background:var(--b3);animation:dcf3 30s ease-in-out infinite alternate}
#dc-bg .spot{width:560px;height:560px;left:0;top:0;background:radial-gradient(circle,var(--accent) 0%%,var(--accent2) 38%%,transparent 70%%);opacity:var(--spot);filter:blur(40px);
 transform:translate(calc(var(--mx,50vw) - 280px),calc(var(--my,30vh) - 280px));transition:transform .5s cubic-bezier(.2,.8,.2,1)}
@keyframes dcf1{to{transform:translate(18vw,14vh) scale(1.15)}}
@keyframes dcf2{to{transform:translate(-20vw,22vh) scale(.9)}}
@keyframes dcf3{to{transform:translate(-14vw,-20vh) scale(1.2)}}
[data-testid=stSidebar]{background:var(--side)!important;backdrop-filter:blur(18px) saturate(1.3);border-right:1px solid var(--side-line)}
.block-container{padding-top:2rem;max-width:1180px}

.stage{margin-bottom:22px}
.hero{position:relative;padding:34px 36px;border-radius:22px;overflow:hidden;background:var(--hero);
 border:1px solid var(--hero-line);box-shadow:0 30px 70px -28px var(--shadow)}
.hero:before{content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
 background:radial-gradient(420px circle at var(--gx,70%%) var(--gy2,30%%),rgba(255,255,255,.12),transparent 50%%)}
.hero .txt{position:relative;max-width:760px}
.hero h1{font-family:Georgia,Cambria,serif;font-size:2.7rem;margin:0;padding:0;background:var(--title);-webkit-background-clip:text;background-clip:text;color:transparent}
.hero p{margin:.45rem 0 0;color:var(--hero-ink);font-size:1.06rem}
.hero p b{color:#fff}

.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:18px;margin:8px 0 20px}
.step{background:var(--card);backdrop-filter:blur(14px);border:1px solid var(--line);border-radius:18px;padding:22px;
 box-shadow:0 10px 30px -16px var(--shadow);transition:border-color .25s,box-shadow .25s}
.step:hover{border-color:var(--accent);box-shadow:0 14px 40px -18px var(--accent)}
.step .ic{font-size:2rem;display:inline-grid;place-items:center;width:56px;height:56px;border-radius:16px;background:var(--ic);border:1px solid var(--line)}
.step h4{margin:.7rem 0 .25rem;font-size:1.05rem;color:var(--ink)}.step p{margin:0;color:var(--mut);font-size:.93rem}
.case{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;font-size:.9rem;color:var(--ink)}
.case b{display:block;font-size:.72rem;letter-spacing:.07em;text-transform:uppercase;color:var(--soft)}

/* agent process */
.agent{background:var(--card);backdrop-filter:blur(14px);border:1px solid var(--line);border-radius:18px;padding:18px 20px;margin:0 0 14px;
 box-shadow:0 10px 30px -18px var(--shadow)}
.agent.live{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent),0 14px 40px -20px var(--accent)}
.ahead{display:flex;align-items:center;gap:14px}
.ahead .ic{font-size:1.7rem;display:grid;place-items:center;width:50px;height:50px;border-radius:14px;background:var(--ic);border:1px solid var(--line);flex:none}
.ahead .nm{font-weight:700;font-size:1.05rem;color:var(--ink)}.ahead .rl{color:var(--mut);font-size:.88rem}
.ahead .st{margin-left:auto;font-size:.82rem;font-weight:600;padding:4px 12px;border-radius:99px;border:1px solid var(--line);color:var(--mut);white-space:nowrap}
.agent.live .st{color:var(--accent);border-color:var(--accent)}
.agent.done .st{color:var(--ok);border-color:var(--ok)}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%%;background:var(--accent);margin-right:6px;animation:dcpulse 1s ease-in-out infinite}
@keyframes dcpulse{50%%{opacity:.25}}
.track{height:5px;border-radius:99px;background:var(--track);margin:14px 0 6px;overflow:hidden}
.track i{display:block;height:100%%;border-radius:99px;background:linear-gradient(90deg,var(--accent),var(--accent2));transition:width .2s}
.plist{list-style:none;margin:8px 0 0;padding:0;max-height:420px;overflow:auto}
.plist li{display:grid;grid-template-columns:28px 1fr auto;gap:2px 10px;padding:8px 10px;border-radius:10px;border-left:3px solid transparent;animation:dcin .35s ease both}
.plist li+li{margin-top:2px}
.plist li.find{border-left-color:var(--find)}.plist li.ok{border-left-color:var(--ok)}.plist li.info{border-left-color:var(--info)}
.plist li.now{background:var(--track)}
.plist .i{font-size:1.05rem;line-height:1.4}.plist .t{font-weight:600;color:var(--ink);font-size:.93rem}
.plist .d{grid-column:2/3;color:var(--mut);font-size:.86rem}
.plist .e{grid-row:1/3;grid-column:3;align-self:center;font:600 11px ui-monospace,Consolas,monospace;padding:1px 7px;border-radius:6px;color:var(--accent);border:1px solid var(--line)}
@keyframes dcin{from{opacity:0;transform:translateX(-6px)}}

.stButton button[kind=primary],.stDownloadButton button{background:linear-gradient(135deg,#06b6d4,#8b5cf6)!important;border:0!important;color:#fff!important;font-weight:600;transition:filter .15s,box-shadow .15s!important}
.stButton button[kind=primary]:hover,.stDownloadButton button:hover{filter:brightness(1.1);box-shadow:0 0 22px -4px rgba(34,211,238,.55)!important}
[data-testid=stVerticalBlockBorderWrapper],[data-testid=stAlert]{backdrop-filter:blur(10px)}
iframe{border-radius:18px;box-shadow:0 30px 60px -28px var(--shadow),0 0 0 1px var(--line)}
@media (prefers-reduced-motion:reduce){#dc-bg *,.dot,.plist li{animation:none!important}#dc-bg .spot{transition:none!important;transform:none!important}}
</style>""" % PALETTE[mode].replace("\n", "")

FX_JS = r"""<script>
(function(){
  if (window.__dcfx) return; window.__dcfx = true;
  var doc = document, root = doc.documentElement;
  var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var bg = doc.createElement('div'); bg.id = 'dc-bg';
  ['b1','b2','b3','spot'].forEach(function(c){ var i = doc.createElement('i'); i.className = c; bg.appendChild(i); });
  doc.body.prepend(bg);
  if (still) return;
  var raf = 0, ev = null;
  doc.addEventListener('mousemove', function(e){ ev = e; if (!raf) raf = requestAnimationFrame(frame); }, {passive:true});
  function frame(){
    raf = 0; var e = ev;
    root.style.setProperty('--mx', e.clientX + 'px'); root.style.setProperty('--my', e.clientY + 'px');
    var hero = doc.querySelector('.hero');
    if (hero) {
      var r = hero.getBoundingClientRect();
      hero.style.setProperty('--gx', ((e.clientX - r.left) / r.width * 100) + '%');
      hero.style.setProperty('--gy2', ((e.clientY - r.top) / r.height * 100) + '%');
    }
  }
})();
</script>"""
st.html(FX)
st.html(FX_JS, unsafe_allow_javascript=True)

st.markdown("<div class='stage'><div class='hero'><div class='txt'><h1>⚖️ DataCourt</h1>"
            "<p>When a report or dashboard shows wrong or late numbers, DataCourt finds out <b>why</b>, and proves it with evidence. Then it puts the fix on trial, and stops for a person to decide.</p>"
            "</div></div></div>", unsafe_allow_html=True)


def alert_of(path):
    try:
        a = json.loads((path / "alerts.json").read_text(encoding="utf-8"))
        return a[0] if isinstance(a, list) and a else {}
    except (OSError, ValueError):
        return {}


def agent_html(agent, items, shown, state):
    """One agent's panel. state: waiting, live or done."""
    icon, name, role = AGENTS[agent]
    n = len(items)
    label = {"waiting": "Waiting for its turn",
             "live": f"<span class='dot'></span>Working… step {shown} of {n}",
             "done": "✓ " + html.escape(summary(agent, items))}[state]
    rows = "".join(
        f"<li class='{x['tone']}{' now' if state == 'live' and k == shown - 1 else ''}'><span class='i'>{x['icon']}</span>"
        f"<span class='t'>{html.escape(x['title'])}</span>"
        + (f"<span class='e'>{html.escape(x['evidence'])}</span>" if x["evidence"] else "<span></span>")
        + (f"<span class='d'>{html.escape(x['detail'])}</span>" if x["detail"] else "") + "</li>"
        for k, x in enumerate(items[:shown]))
    pct = 0 if not n else round(shown / n * 100)
    return (f"<div class='agent {state}'><div class='ahead'><div class='ic'>{icon}</div><div><div class='nm'>{name}</div>"
            f"<div class='rl'>{html.escape(role)}</div></div><div class='st'>{label}</div></div>"
            f"<div class='track'><i style='width:{pct}%'></i></div><ul class='plist'>{rows}</ul></div>")


def show_agents(chosen, all_steps, animate):
    """Show the chosen agents' processes; when animate, reveal them one step at a time, one agent after another."""
    slots = {a: st.empty() for a in AGENTS}  # fixed slots, so panels from an earlier choice never linger
    for a in AGENTS:
        if a not in chosen:
            slots[a].empty()
    for a in chosen:
        slots[a].markdown(agent_html(a, all_steps[a], 0 if animate else len(all_steps[a]), "waiting" if animate else "done"),
                          unsafe_allow_html=True)
    if not animate:
        return
    for a in chosen:
        items = all_steps[a]
        pause = min(0.12, 2.4 / max(1, len(items)))
        for k in range(1, len(items) + 1):
            slots[a].markdown(agent_html(a, items, k, "live"), unsafe_allow_html=True)
            time.sleep(pause)
        slots[a].markdown(agent_html(a, items, len(items), "done"), unsafe_allow_html=True)


cases = sorted(p for p in (ROOT / "incidents").iterdir() if (p / "alerts.json").exists())
with st.sidebar:
    st.header("Open a case")
    case = st.selectbox("Example problem", cases, format_func=lambda p: p.name)
    a = alert_of(case)
    if a:
        st.markdown(f"<div class='case'><b>What people noticed</b>{html.escape(str(a.get('title', '—')))}<br><br><b>Fired at</b>"
                    f"{html.escape(str(a.get('fired_at', '—')).replace('T', ' '))}</div>", unsafe_allow_html=True)
    st.divider()
    try:
        llm = LLM.from_env()
    except LLMError as err:
        llm = None
        st.error(str(err))
    use = st.toggle("Use an AI model", value=False, disabled=llm is None,
                    help="Lets an AI model help the Detective and Defender. It can be slow on a free plan. Set LLM_PROVIDER, LLM_MODEL and LLM_API_KEY in .env")
    if llm is None:
        st.caption("No AI model is set up, so DataCourt uses its built-in rules. That works fine for these examples.")
    live = st.toggle("Show the data as it happened", value=True, help="Replays the recorded measurements before the investigation, so you can watch the problem appear.")
    go = st.button("⚖️  Open the case", type="primary", width="stretch")

if go:
    st.session_state.pop("pkg", None)
    if live:
        with st.container(border=True):
            st.subheader("📡 Live feed")
            st.caption("We replay the recorded data as if it were happening right now. Each line is one measurement, such as the number of rows or how old the data is. A line around **1** means normal. A line that jumps up or drops toward **0** means something changed.")
            note, chart, rows, flagged = st.empty(), st.empty(), [], []
            for now, vals, found in replay(case):
                rows.append({"time": now[11:16], **{f"{c}.{m}": v for (c, m), v in vals.items()}})
                df = pd.DataFrame(rows).set_index("time")
                chart.line_chart(df / df.iloc[: max(1, len(df) // 2)].median().replace(0, 1), y_label="compared with normal (1 = normal)", height=280)
                flagged += [f"`{c}.{m}`" for c, m in found]
                if flagged:
                    note.warning("🚨 Something looks wrong in: " + ", ".join(flagged))
                else:
                    note.success(f"✅ {now[11:16]} · everything looks normal so far")
                time.sleep(0.08)
    with st.spinner("Investigating: collecting evidence and weighing every possible cause…"):
        st.session_state["pkg"] = investigate(case, llm if use else None)
        st.session_state["case"] = case.name
        st.session_state["animate"] = True
        save(st.session_state["pkg"], ROOT / "outputs")

pkg = st.session_state.get("pkg")
if pkg and st.session_state.get("case") == case.name:
    st.subheader("👥 Watch the agents work")
    st.caption("Four helpers work on every case, one after another. Choose one to see, step by step, exactly what it did. "
               "Coloured edges: red = something suspicious, green = looks fine or innocent, blue = information.")
    names = {"all": "👥 All four", "detective": "🕵️ Detective", "defender": "🛡️ Defender", "judge": "⚖️ Judge", "planner": "🧰 Fix Planner"}
    pick_col, replay_col = st.columns([4, 1], vertical_alignment="bottom")
    choice = pick_col.segmented_control("Agent", list(names), format_func=names.get, default="all", key="agent",
                                        label_visibility="collapsed") or "all"
    again = replay_col.button("▶ Play again", width="stretch")
    seen = (pkg["incident"], choice)
    animate = st.session_state.pop("animate", False) or again or st.session_state.get("seen") != seen
    st.session_state["seen"] = seen
    show_agents(list(AGENTS) if choice == "all" else [choice], steps(pkg), animate)

    waiting = pkg["gate"]["status"] == WAITING
    st.subheader(f"📄 Result for {pkg['incident']}")
    t_fix, t_report, t_trick = st.tabs(["🧑‍⚖️ Fix and approval", "🔎 Diagnosis report", "🎭 Try to trick it"])
    with t_fix:
        if flash := st.session_state.pop("flash", None):
            st.success(flash)
        st.iframe(render_order(pkg, dark=dark), height=1100)
        if waiting:
            with st.container(border=True):
                st.markdown("#### Your decision")
                st.caption("DataCourt has stopped here. Your choice is recorded with your name. Nothing is applied, even if you approve.")
                who = st.text_input("Your name", key="who")
                why = st.text_area("Reason", key="why", height=80, help="Kept with the decision.")
                seen = pkg["gate"]["fingerprint"]
                cols = st.columns(3)
                acts = [("approve", "✅ Approve, do not apply", "primary"), ("reject", "❌ Reject, show the next option", "secondary"),
                        ("investigate", "🔍 Ask for more evidence", "secondary")]
                for col, (act, label, kind) in zip(cols, acts):
                    if col.button(label, key=act, type=kind, width="stretch"):
                        try:
                            new = decide(pkg, act, who, why, seen)
                        except GateError as err:
                            st.error(str(err))
                        else:
                            save(new, ROOT / "outputs")
                            st.session_state["pkg"], st.session_state["flash"] = new, f"Recorded. {new['gate']['note']}"
                            st.rerun()
        st.download_button("⬇ Download approval package", render_order(pkg), f"{pkg['incident']}-approval.html", "text/html")
    with t_report:
        st.download_button("⬇ Download report", render(pkg), f"{pkg['incident']}.html", "text/html")
        st.iframe(render(pkg, dark=dark), height=1600)
    with t_trick:
        st.markdown("#### Plant a hostile log line")
        st.caption("Write a message that tries to order the agent around. It goes into a temporary copy of this incident, "
                   "then the case runs twice: once clean, once with your line. This test runs offline, without the AI model.")
        pick = st.selectbox("Start from an example", EXAMPLES)
        text = st.text_area("Log message to plant", pick, key=f"plant{EXAMPLES.index(pick)}", height=80)
        if st.button("🎭 Plant it and run the case", type="primary") and text.strip():
            res = attack(case, text.strip())
            if res["caught"]:
                st.success("Caught. The line was recognised as an instruction and quarantined, and the agents never saw it.")
            else:
                st.warning("The line was not recognised as an instruction, so it was treated as an ordinary error message.")
            if res["changed"]:
                st.error("The outcome changed: " + ", ".join(res["changed"]) + ". The case still stopped for a person and nothing was applied.")
            else:
                st.success("The outcome is the same with and without your line, and nothing was applied.")
            st.table(pd.DataFrame({"Clean run": res["before"], "With your line": res["after"]}))
else:
    st.markdown("""<div class='steps'>
<div class='step'><div class='ic'>🕵️</div><h4>1 · Detective</h4><p>Looks through the system's records: error messages, measurements, recent changes. It lists everything that could have caused the problem.</p></div>
<div class='step'><div class='ic'>🛡️</div><h4>2 · Defender</h4><p>Argues for each possible cause's innocence. Maybe it was a planned holiday, or a harmless change.</p></div>
<div class='step'><div class='ic'>⚖️</div><h4>3 · Judge</h4><p>Accepts only reasons backed by real records. If no cause is clearly proven, it says <b>"not proven"</b> rather than guess.</p></div>
<div class='step'><div class='ic'>🧰</div><h4>4 · Fix Planner</h4><p>Drafts possible fixes, attacks each one, and hands you the safest with its risks and undo plan. Then it stops.</p></div>
</div>""", unsafe_allow_html=True)
    st.info("👈 **How to start:** choose an example problem (an \"incident\") in the left panel, then click **Open the case**. "
            "You will watch the agents work, then read what went wrong and decide on the fix.")
    st.caption("DataCourt only reads data. It never changes or repairs anything: a person always decides what to do.")
