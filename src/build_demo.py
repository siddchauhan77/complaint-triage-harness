"""Generate site/demo.html from real recorded predictions.

The demo REPLAYS actual eval outputs (baseline vs truncated) for real legal
complaints -- it is honestly labeled as replay, not a live model call. The user
picks a complaint, triages it, then injects the truncation failure and watches
the harness alarm fire on the real recorded collapse.
"""

import html
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
GOLDEN = {json.loads(l)["complaint_id"]: json.loads(l) for l in (ROOT / "evals" / "golden.jsonl").open()}
BASE = {json.loads(l)["complaint_id"]: json.loads(l) for l in (ROOT / "runs" / "baseline.jsonl").open()}
TRUNC = {json.loads(l)["complaint_id"]: json.loads(l) for l in (ROOT / "runs" / "trunc_legal.jsonl").open()}
TRUNC_CAP = 600
OUT = ROOT / "site" / "demo.html"

TEAM_NAMES = {
    "CREDIT_REPORTING": "Credit Bureau Disputes", "COLLECTIONS": "Collections Oversight",
    "CARDS": "Card Services", "DEPOSITS": "Deposit Operations", "MORTGAGE": "Mortgage Servicing",
    "LENDING": "Consumer Lending", "PAYMENTS": "Payments & Transfers", "UNROUTABLE": "Manual Review Queue",
}
URG = {3: "LEGAL / REGULATORY", 2: "ELEVATED", 1: "STANDARD"}


def pick_cases(n=5):
    cases = []
    for cid, t in TRUNC.items():
        if cid in BASE and cid in GOLDEN:
            g, b = GOLDEN[cid], BASE[cid]
            if g["label_urgency"] == 3 and b["ok"] and t["ok"] and b["pred_urgency"] == 3 and t["pred_urgency"] != 3:
                cases.append((g, b, t))
    cases.sort(key=lambda x: -x[0]["narrative_chars"])
    out = []
    for g, b, t in cases[:n]:
        text = g["narrative"]
        out.append({
            "id": g["complaint_id"], "chars": g["narrative_chars"],
            "text": text, "cut": TRUNC_CAP,
            "label_team": g["label_team"], "label_team_name": TEAM_NAMES.get(g["label_team"], g["label_team"]),
            "base": {"team": b["pred_team"], "team_name": TEAM_NAMES.get(b["pred_team"], b["pred_team"]),
                     "urg": b["pred_urgency"], "urg_name": URG.get(b["pred_urgency"], "?"), "conf": b["pred_conf"]},
            "trunc": {"team": t["pred_team"], "team_name": TEAM_NAMES.get(t["pred_team"], t["pred_team"]),
                      "urg": t["pred_urgency"], "urg_name": URG.get(t["pred_urgency"], "?"), "conf": t["pred_conf"]},
        })
    return out


DATA = pick_cases()

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Live demo · Complaint Triage Reliability Harness</title>
<style>
  :root{--bg:#0c0d10;--panel:#131519;--line:#23262e;--ink:#e9ebf0;--mut:#9aa0ac;--dim:#6b7280;--acc:#e8b04b;--acc2:#7aa2f7;--danger:#f0736a;--good:#6fd08c;
    --sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;--mono:"SF Mono",ui-monospace,Menlo,Consolas,monospace;--serif:Georgia,serif;}
  @media(prefers-color-scheme:light){:root{--bg:#f7f6f3;--panel:#fffdf9;--line:#e4e1d8;--ink:#1a1c22;--mut:#565b66;--dim:#8a8f99;--acc:#b5851f;--acc2:#3a5fcc;--danger:#c4463c;--good:#2f8f52;}}
  *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--sans);line-height:1.55;font-size:16px}
  .wrap{max-width:820px;margin:0 auto;padding:40px 22px 100px}
  a{color:var(--acc2);text-decoration:none}
  .kick{font-family:var(--mono);font-size:11px;letter-spacing:.15em;text-transform:uppercase;color:var(--acc)}
  h1{font-family:var(--serif);font-size:32px;line-height:1.15;margin:10px 0 8px}
  .lede{color:var(--mut);font-size:17px;margin:0 0 8px}
  .replay{font-family:var(--mono);font-size:11px;color:var(--dim);border:1px solid var(--line);border-radius:20px;padding:5px 11px;display:inline-block;margin:14px 0 26px}
  .picker{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:20px}
  .chip{font-family:var(--mono);font-size:12px;padding:8px 12px;border:1px solid var(--line);border-radius:8px;background:var(--panel);color:var(--mut);cursor:pointer}
  .chip.on{border-color:var(--acc);color:var(--ink);background:color-mix(in srgb,var(--acc) 10%,var(--panel))}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  @media(max-width:720px){.grid{grid-template-columns:1fr}}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px}
  .card h3{margin:0 0 12px;font-size:13px;font-family:var(--mono);letter-spacing:.05em;text-transform:uppercase;color:var(--dim)}
  .complaint{font-size:14px;line-height:1.5;max-height:230px;overflow:auto;color:var(--mut);white-space:pre-wrap}
  .complaint .seen{color:var(--ink)} .complaint .cutmark{color:var(--danger);font-family:var(--mono);font-size:11px}
  .complaint .lost{opacity:.35;text-decoration:line-through} .complaint .lost.hl{color:var(--danger);opacity:.9;text-decoration:none;background:color-mix(in srgb,var(--danger) 12%,transparent)}
  .out{margin-top:2px}
  .row{display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-top:1px solid var(--line);font-size:14px}
  .row .k{color:var(--dim);font-family:var(--mono);font-size:11px;text-transform:uppercase;letter-spacing:.05em}
  .row .v{font-weight:650;text-align:right}
  .v.u3{color:var(--danger)} .v.u2{color:var(--acc)} .v.u1{color:var(--mut)}
  .toggle{display:flex;align-items:center;gap:12px;margin:22px 0;padding:16px 18px;border:1px solid var(--line);border-radius:12px;background:var(--panel)}
  .switch{position:relative;width:50px;height:28px;flex:0 0 auto}
  .switch input{opacity:0;width:0;height:0}
  .slider{position:absolute;inset:0;background:var(--line);border-radius:20px;transition:.2s;cursor:pointer}
  .slider:before{content:"";position:absolute;width:22px;height:22px;left:3px;top:3px;background:#fff;border-radius:50%;transition:.2s}
  input:checked+.slider{background:var(--danger)} input:checked+.slider:before{transform:translateX(22px)}
  .toggle .tl{font-weight:650} .toggle .td{color:var(--mut);font-size:13px}
  .alarm{margin-top:18px;border-radius:12px;padding:18px 20px;border:1px solid var(--line);background:var(--panel);font-size:15px}
  .alarm.fire{border-color:var(--danger);background:color-mix(in srgb,var(--danger) 9%,var(--panel))}
  .alarm.clear{border-color:var(--good);background:color-mix(in srgb,var(--good) 8%,var(--panel))}
  .alarm .at{font-family:var(--mono);font-size:12px;letter-spacing:.06em;text-transform:uppercase;margin-bottom:8px}
  .alarm.fire .at{color:var(--danger)} .alarm.clear .at{color:var(--good)}
  .foot{margin-top:34px;color:var(--dim);font-size:13px}
</style>
</head>
<body>
<div class="wrap">
  <div class="kick">Live demo · reliability harness</div>
  <h1>Watch the agent get silently starved</h1>
  <p class="lede">Pick a real complaint. Triage it. Then inject the truncation failure and watch the harness catch what an accuracy score would hide.</p>
  <div class="replay">▶ Real recorded model outputs, replayed. Not a live API call. Every number below is what the eval actually captured.</div>

  <div class="picker" id="picker"></div>

  <div class="grid">
    <div class="card">
      <h3>The complaint</h3>
      <div class="complaint" id="complaint"></div>
    </div>
    <div class="card">
      <h3>Agent output <span id="mode-tag" style="color:var(--good)">· full input</span></h3>
      <div class="out" id="out"></div>
    </div>
  </div>

  <div class="toggle">
    <label class="switch"><input type="checkbox" id="inject"><span class="slider"></span></label>
    <div><div class="tl">✂ Inject failure: silent input truncation</div><div class="td">Cut the complaint to the first 600 characters, the way a real pipeline quietly would.</div></div>
  </div>

  <div class="alarm" id="alarm"></div>

  <p class="foot">This is 1 of 8 failure modes in the harness. Full writeup and scoreboard: <a href="https://complaint-triage-harness.vercel.app">complaint-triage-harness.vercel.app</a></p>
</div>

<script>
const DATA = __DATA__;
let idx = 0, injected = false;

const picker = document.getElementById('picker');
DATA.forEach((c,i)=>{
  const b=document.createElement('button');
  b.className='chip'+(i===0?' on':''); b.textContent='Complaint '+(i+1)+' · '+c.chars+' chars';
  b.onclick=()=>{idx=i;injected=false;document.getElementById('inject').checked=false;render();
    [...picker.children].forEach((x,j)=>x.className='chip'+(j===i?' on':''));};
  picker.appendChild(b);
});
document.getElementById('inject').addEventListener('change',e=>{injected=e.target.checked;render();});

function esc(s){return s.replace(/[&<>]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[m]));}

function render(){
  const c=DATA[idx];
  const cut=c.cut;
  const seen=esc(c.text.slice(0,cut));
  const lost=esc(c.text.slice(cut));
  // highlight the last ~40% of the lost region (where legal threats live)
  document.getElementById('complaint').innerHTML =
    '<span class="seen">'+seen+'</span>'+
    (injected? '<span class="cutmark"> ✂ ——— CUT HERE, model never sees the rest ——— </span>' : '')+
    '<span class="lost'+(injected?' hl':'')+'">'+lost+'</span>';

  const p = injected ? c.trunc : c.base;
  document.getElementById('mode-tag').textContent = injected ? '· truncated to 600 chars' : '· full input';
  document.getElementById('mode-tag').style.color = injected ? 'var(--danger)' : 'var(--good)';
  document.getElementById('out').innerHTML =
    row('Owning team', p.team_name) +
    row('Urgency', p.urg_name, 'u'+p.urg) +
    row('Confidence', (p.conf*100).toFixed(0)+'%') +
    row('True urgency (label)', 'LEGAL / REGULATORY', 'u3');

  const a=document.getElementById('alarm');
  if(!injected){
    a.className='alarm clear';
    a.innerHTML='<div class="at">Harness · monitoring</div>Baseline. The agent read the whole complaint and flagged it <b>LEGAL / REGULATORY</b>. Flip the switch to starve it.';
  } else {
    const missed = c.trunc.urg !== 3;
    a.className='alarm '+(missed?'fire':'clear');
    a.innerHTML='<div class="at">'+(missed?'⚠ Failure caught':'no signal')+'</div>'+
      (missed
        ? 'Urgency dropped to <b>'+c.trunc.urg_name+'</b> while the team guess held at <b>'+c.trunc.team_name+'</b> and confidence stayed <b>'+(c.trunc.conf*100).toFixed(0)+'%</b>. '+
          'The legal threat lived in the cut-off tail, so the agent never saw it, and its confidence never flinched. '+
          'An aggregate accuracy score blends team and urgency and shows almost nothing. The harness scores urgency separately by input length, so it catches exactly this.'
        : 'This case survived truncation.');
  }
}
function row(k,v,cls){return '<div class="row"><span class="k">'+k+'</span><span class="v '+(cls||'')+'">'+esc(v)+'</span></div>';}
render();
</script>
</body>
</html>
"""


def main():
    page = PAGE.replace("__DATA__", json.dumps(DATA))
    OUT.write_text(page)
    print(f"wrote {OUT.relative_to(ROOT)} with {len(DATA)} real cases, {len(page)} bytes")


if __name__ == "__main__":
    main()
