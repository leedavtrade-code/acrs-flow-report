"""Interactive stock board (single HTML file, data embedded, vanilla JS)."""
import json

from ..report import CSS as BASE_CSS

CSS = BASE_CSS + """
main{max-width:1320px}
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}
.btn{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:99px;padding:6px 12px;font:inherit;font-size:13px;cursor:pointer}
.btn.on{background:var(--acc);border-color:var(--acc);color:#fff}
select,input[type=search]{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:8px;padding:6px 10px;font:inherit;font-size:13px}
input[type=search]{min-width:180px;flex:1;max-width:280px}
label.tg{font-size:13px;color:var(--mute);display:flex;gap:6px;align-items:center}
.preset-note{font-size:13px;color:var(--mute);min-height:1.4em}
#tbl{max-height:72vh;overflow:auto}
#tbl table{font-size:12.8px}
#tbl th{cursor:pointer;user-select:none;z-index:2}
#tbl th.s::after{content:" ▾"}#tbl th.s.asc::after{content:" ▴"}
#tbl td:first-child,#tbl th:first-child{position:sticky;left:0;background:var(--card);z-index:1}
#tbl th:first-child{z-index:3}
#tbl tbody tr{cursor:pointer}#tbl tbody tr:hover td{background:var(--soft)}
.pill{display:inline-block;width:38px;height:7px;border-radius:4px;background:var(--line);position:relative;vertical-align:middle}
.pill i{position:absolute;left:0;top:0;bottom:0;border-radius:4px}
.pill.pq1 i{background:var(--neg)}.pill.pq2 i{background:color-mix(in srgb,var(--neg) 50%,var(--mute))}
.pill.pq3 i{background:var(--mute)}.pill.pq4 i{background:color-mix(in srgb,var(--pos) 50%,var(--mute))}
.pill.pq5 i{background:var(--pos)}
.cs{display:inline-block;min-width:34px;padding:1px 6px;border-radius:6px;font-weight:700;text-align:center}
.cs.sc1{background:color-mix(in srgb,var(--neg) 30%,transparent);color:var(--neg)}
.cs.sc2{background:color-mix(in srgb,var(--neg) 15%,transparent);color:color-mix(in srgb,var(--neg) 70%,var(--ink))}
.cs.sc3{background:var(--soft);color:var(--mute)}
.cs.sc4{background:color-mix(in srgb,var(--pos) 15%,transparent);color:color-mix(in srgb,var(--pos) 70%,var(--ink))}
.cs.sc5{background:color-mix(in srgb,var(--pos) 30%,transparent);color:var(--pos)}
.fl{display:inline-block;font-size:11px;padding:0 6px;border-radius:99px;margin:1px 2px 1px 0;white-space:nowrap}
.fl.good{background:var(--chip-buy);color:var(--pos)}.fl.bad{background:var(--chip-sell);color:var(--neg)}
.fl.warn{background:var(--warn);color:var(--ink);border:1px solid var(--warnline)}
.chipS{display:inline-flex;gap:6px;align-items:center;border:1px solid var(--line);border-radius:99px;padding:3px 10px;font-size:12.5px}
.chipS.held{border-color:var(--acc);background:var(--chip-hold)}.chipS.up{background:var(--chip-buy)}.chipS.down{opacity:.6}
#dlg{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;align-items:flex-start;justify-content:center;padding:4vh 12px;z-index:10;overflow:auto}
#dlg.open{display:flex}
#card{background:var(--card);color:var(--ink);border-radius:14px;max-width:860px;width:100%;padding:22px;border:1px solid var(--line)}
#card h2{font-size:22px}
.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:12px 0}
.m{border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.m.mq1{border-color:color-mix(in srgb,var(--neg) 40%,var(--line))}.m.mq5{border-color:color-mix(in srgb,var(--pos) 40%,var(--line))}
.m.mq1 b{color:var(--neg)}.m.mq2 b{color:color-mix(in srgb,var(--neg) 50%,var(--ink))}
.m.mq4 b{color:color-mix(in srgb,var(--pos) 50%,var(--ink))}.m.mq5 b{color:var(--pos)}
.m span{color:var(--mute);font-size:12px;display:block}.m b{font-size:18px;font-variant-numeric:tabular-nums}
.m small{display:block;color:var(--mute);font-size:11.5px}
.x{float:right;border:0;background:none;color:var(--mute);font-size:24px;cursor:pointer;line-height:1}
.fs{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:4px 14px;font-size:13px}
dl.def{display:grid;grid-template-columns:max-content 1fr;gap:6px 16px;font-size:13.5px;margin:0}dl.def dt{font-weight:600}dl.def dd{margin:0;color:var(--mute)}
svg.sp{width:100%;height:70px}
.crash{display:inline-block;min-width:38px;text-align:center;border-radius:6px;padding:0 5px;font-weight:600}
.crash.q1{background:var(--chip-buy);color:var(--pos)}.crash.q2{background:var(--chip-buy);color:var(--pos);opacity:.75}
.crash.q3{background:var(--soft)}.crash.q4{background:var(--chip-sell);color:var(--neg);opacity:.75}.crash.q5{background:var(--chip-sell);color:var(--neg)}
"""

JS = r"""
const D = __DATA__;
const S = D.stocks;
const $ = s => document.querySelector(s);
const fmt = {
  pct:(v,d=1)=>v==null?'–':(v*100).toFixed(d).replace('-','−')+'%',
  spct:(v,d=1)=>v==null?'–':((v>0?'+':'')+(v*100).toFixed(d)).replace('-','−')+'%',
  x:(v,d=1)=>v==null?'–':v.toFixed(d).replace('-','−'),
  usd:v=>v==null?'–':'$'+v.toFixed(2),
  cap:v=>v==null?'–':v>=1e12?'$'+(v/1e12).toFixed(2)+'T':v>=1e9?'$'+(v/1e9).toFixed(1)+'B':'$'+(v/1e6).toFixed(0)+'M',
  int:v=>v==null?'–':String(v),
};
const cls = v => v==null?'':(v>0?'p':(v<0?'n':''));
const COLS = [
  ['ticker','Ticker',r=>`<b>${r.ticker}</b>`,'s'],
  ['name','Company',r=>`<span title="${r.industry}">${r.name.length>24?r.name.slice(0,23)+'…':r.name}</span>`,'s'],
  ['sector','Sector',r=>`<span class="sub">${r.sector}</span>`,'s'],
  ['composite','Score',r=>r.composite==null?'–':`<span class="cs sc${scq(r.composite)}">${Math.round(r.composite*100)}</span>`],
  ['value','Value',r=>pill(r.value)],['quality','Quality',r=>pill(r.quality)],
  ['growth','Growth',r=>pill(r.growth)],['momentum','Mom.',r=>pill(r.momentum)],
  ['price','Price',r=>fmt.usd(r.price)],['mcap','Mkt cap',r=>fmt.cap(r.mcap)],
  ['pe','P/E',r=>fmt.x(r.pe)],['peg','PEG',r=>fmt.x(r.peg,2)],['pegy','PEGY',r=>`<span class="${r.pegy!=null&&r.pegy<1?'p':''}">${fmt.x(r.pegy,2)}</span>`],
  ['div_yield','Yield',r=>fmt.pct(r.div_yield)],['eps_g3','EPS 3y',r=>`<span class="${cls(r.eps_g3)}">${fmt.spct(r.eps_g3,0)}</span>`],
  ['rev_g1','Rev 1y',r=>`<span class="${cls(r.rev_g1)}">${fmt.spct(r.rev_g1,0)}</span>`],
  ['roe','ROE',r=>`<span class="${r.roe!=null&&r.roe>.15?'p':r.roe!=null&&r.roe<0?'n':''}">${fmt.pct(r.roe,0)}</span>`],['roa','ROA',r=>`<span class="${r.roa!=null&&r.roa>.1?'p':r.roa!=null&&r.roa<0?'n':''}">${fmt.pct(r.roa,1)}</span>`],['fcf_yield','FCF yld',r=>fmt.pct(r.fcf_yield)],
  ['fscore','F',r=>fmt.int(r.fscore)],
  ['crash_p30','Crash risk',r=>r.crash_p30==null?'–':`<span class="crash q${r.vol_q}" title="Chance of a 30%+ drop within 12 months, from stocks this volatile 2013-2025">${Math.round(r.crash_p30*100)}%</span>`],
  ['r12_1','12-1m',r=>`<span class="${cls(r.r12_1)}">${fmt.spct(r.r12_1,0)}</span>`],
  ['rs6_sector','vs sector 6m',r=>`<span class="${cls(r.rs6_sector)}">${fmt.spct(r.rs6_sector,0)}</span>`],
  ['flags','Flags',r=>r.flags.map(([k,t])=>`<span class="fl ${k}">${t}</span>`).join(''),'n'],
];
function pq(v){return v==null?3:v<.2?1:v<.4?2:v<.6?3:v<.8?4:5}
function pill(v){return v==null?'–':`<span class="pill pq${pq(v)}" title="${Math.round(v*100)}th pct in sector"><i style="width:${Math.round(v*100)}%"></i></span>`}
function scq(v){return v==null?3:v<.2?1:v<.35?2:v<.5?3:v<.65?4:5}

const PRESETS = {
  all:{label:'All',note:'Every S&P 500 stock with SEC data, ranked by the composite score.',f:r=>true},
  garp:{label:'Growth at a fair price',note:'PEGY below 1, earnings growing over 3 years, and quality in the top half of its sector.',f:r=>r.pegy!=null&&r.pegy<1&&r.eps_g3>0&&r.quality>=.5},
  compound:{label:'Quality compounders',note:'Top-20% quality, top-half growth, F-score 6 or higher, above the 200-day.',f:r=>r.quality>=.8&&r.growth>=.5&&r.fscore>=6&&r.vs_sma200>0},
  value:{label:'Deep value, not a trap',note:'Top-20% value, F-score 6 or higher, and no value-trap flag.',f:r=>r.value>=.8&&r.fscore>=6&&!r.flags.some(f=>f[1]==='Value-trap risk')},
  mom:{label:'Momentum + sector tailwind',note:'Top-20% momentum in a sector that is in an uptrend or held by the ACRS2 rotation.',f:r=>r.momentum>=.8&&r.flags.some(f=>f[1].startsWith('Sector held')||f[1]==='Sector in uptrend')},
  income:{label:'Dividend income',note:'Yield of 2.5% or more, F-score 6 or higher, FCF covers the dividend, no leverage flag.',f:r=>r.div_yield>=.025&&r.fscore>=6&&(r.fcf_yield==null||r.fcf_yield>r.div_yield)&&!r.flags.some(f=>f[1]==='High leverage')},
};
let state = {preset:'all', sector:'', q:'', key:'composite', asc:false, tail:false, noloss:false, calm:false};

function rows(){
  const P = PRESETS[state.preset].f;
  let out = S.filter(r=>!r.no_fundamentals||state.preset==='all').filter(P)
    .filter(r=>!state.sector||r.sector===state.sector)
    .filter(r=>!state.q||(r.ticker+' '+r.name+' '+r.industry).toLowerCase().includes(state.q))
    .filter(r=>!state.tail||r.flags.some(f=>f[1].startsWith('Sector held')||f[1]==='Sector in uptrend'))
    .filter(r=>!state.noloss||(r.eps!=null&&r.eps>0))
    .filter(r=>!state.calm||r.vol_q!==5);
  const k = state.key, dir = state.asc?1:-1;
  out.sort((a,b)=>{const x=a[k],y=b[k]; if(x==null&&y==null)return 0; if(x==null)return 1; if(y==null)return -1;
    return (typeof x==='string'?x.localeCompare(y):x-y)*dir;});
  return out;
}
function draw(){
  const R = rows();
  $('#count').textContent = `${R.length} stocks`;
  $('#pnote').textContent = PRESETS[state.preset].note;
  const head = '<tr>'+COLS.map(([k,l,,t])=>`<th data-k="${k}" class="${t==='s'||t==='n'?'l':''} ${state.key===k?'s'+(state.asc?' asc':''):''}">${l}</th>`).join('')+'</tr>';
  const body = R.map(r=>`<tr data-t="${r.ticker}">`+COLS.map(([k,,f,t])=>`<td class="${t==='s'||t==='n'?'l':''}">${f(r)}</td>`).join('')+'</tr>').join('');
  $('#tbl').innerHTML = `<table><thead>${head}</thead><tbody>${body||'<tr><td colspan=23 class="l sub">No stocks match.</td></tr>'}</tbody></table>`;
  document.querySelectorAll('#tbl th').forEach(th=>th.onclick=()=>{const k=th.dataset.k; if(k==='flags')return;
    if(state.key===k)state.asc=!state.asc; else {state.key=k; state.asc=['pe','peg','pegy','ticker','name','sector'].includes(k);} draw();});
  document.querySelectorAll('#tbl tbody tr[data-t]').forEach(tr=>tr.onclick=()=>open(tr.dataset.t));
}
function spark(pts, label){
  if(!pts||pts.length<2) return '<p class="sub">Not enough history.</p>';
  const v = pts.map(p=>Array.isArray(p)?p[1]:p); const lo=Math.min(...v), hi=Math.max(...v), W=400, H=70;
  const X=i=>4+i/(v.length-1)*(W-8), Y=x=>H-6-(hi===lo?.5:(x-lo)/(hi-lo))*(H-12);
  const zero = lo<0&&hi>0?`<line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--line)"/>`:'';
  return `<div><div class="sub">${label}</div><svg class="sp" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${zero}<polyline fill="none" stroke="var(--acc)" stroke-width="2" vector-effect="non-scaling-stroke" points="${v.map((x,i)=>X(i)+','+Y(x)).join(' ')}"/></svg></div>`;
}
function M(l,v,s='',q=''){return `<div class="m${q?' mq'+q:''}">`+`<span>${l}</span><b>${v}</b>${s?`<small>${s}</small>`:''}</div>`}
function open(t){
  const r = S.find(x=>x.ticker===t); if(!r) return;
  const big = v=>v==null?'–':Math.round(v*100);
  const tests = r.fscore_tests?Object.entries(r.fscore_tests).map(([k,v])=>`<span class="${v?'ok':'no'}">${v?'✓':'✗'} ${k}</span>`).join(''):'';
  const revh = (r.rev_hist||[]).map(p=>[p[0],p[1]/1e9]);
  $('#card').innerHTML = `<button class="x" aria-label="Close" onclick="document.getElementById('dlg').classList.remove('open')">×</button>
  <h2>${r.ticker} · ${r.name}</h2><div class="sub">${r.sector} · ${r.industry} · sector ETF ${r.sector_etf} · latest quarter ${r.eps_period_end||'–'}${r.stale_days!=null?` (${r.stale_days} days ago)`:''}</div>
  <div style="margin:8px 0">${r.flags.map(([k,t])=>`<span class="fl ${k}">${t}</span>`).join('')}</div>
  <div class="grid3">${M('Composite score',big(r.composite),`rank ${r.rank?Math.round(r.rank):'–'} of ${S.length}`,scq(r.composite))}${M('Value',big(r.value),'percentile in sector',pq(r.value))}${M('Quality',big(r.quality),'percentile in sector',pq(r.quality))}${M('Growth',big(r.growth),'percentile in sector',pq(r.growth))}${M('Momentum',big(r.momentum),'percentile in sector',pq(r.momentum))}</div>
  <h3 class="sub">Valuation</h3><div class="grid3">
   ${M('Price',fmt.usd(r.price),'Mkt cap '+fmt.cap(r.mcap))}${M('P/E (TTM)',fmt.x(r.pe),'EPS '+fmt.usd(r.eps))}
   ${M('PEG',fmt.x(r.peg,2),'P/E ÷ 3y EPS growth %')}${M('PEGY',fmt.x(r.pegy,2),'P/E ÷ (growth % + yield %)')}
   ${M('Dividend yield',fmt.pct(r.div_yield,2))}${M('EV/EBIT',fmt.x(r.ev_ebit))}${M('P/S',fmt.x(r.ps,2))}${M('P/B',fmt.x(r.pb,2))}
   ${M('FCF yield',fmt.pct(r.fcf_yield))}${M('Shareholder yield',fmt.pct(r.sh_yield),'dividends + buybacks')}</div>
  <h3 class="sub">Growth & quality</h3><div class="grid3">
   ${M('EPS growth 3y',fmt.spct(r.eps_g3),'compound annual')}${M('EPS growth 1y',fmt.spct(r.eps_g1))}
   ${M('Revenue growth 1y',fmt.spct(r.rev_g1))}${M('Revenue growth 3y',fmt.spct(r.rev_g3),'compound annual')}
   ${M('ROE',fmt.pct(r.roe))}${M('ROA',fmt.pct(r.roa))}${M('Gross margin',fmt.pct(r.gross_margin))}${M('Operating margin',fmt.pct(r.op_margin))}${M('Net margin',fmt.pct(r.net_margin))}
   ${M('Debt / equity',fmt.x(r.debt_equity,2))}${M('Interest cover',fmt.x(r.int_cover),'EBIT ÷ interest')}
   ${M('Accruals',fmt.pct(r.accruals),'(NI − OCF) ÷ assets, lower is better')}${M('Share count 1y',fmt.spct(r.dilution),'+ means dilution')}</div>
  <h3 class="sub">Crash risk (verified: held in 13 of 13 years and in rising and falling markets)</h3>
  ${r.crash_p30==null?'<p class="sub">Not enough price history.</p>':`<div class="grid3">
   ${M('Chance of a 30%+ drop',fmt.pct(r.crash_p30,0),'within 12 months · volatility group '+r.vol_q+' of 5')}
   ${M('Chance of a 20%+ drop',fmt.pct(r.crash_p20,0))}${M('Chance of a 50%+ drop',fmt.pct(r.crash_p50,0))}
   ${M('Typical worst drop',fmt.pct(r.crash_dd_median,0),'median, next 12 months')}
   ${M('Range across years',fmt.pct(r.crash_p30_year_min,0)+' – '+fmt.pct(r.crash_p30_year_max,0),'30%+ drop odds, calmest year to 2020 crash year')}
   ${M('Equal-risk size',fmt.x(r.size_x,2)+'×','vs a typical stock: same risk per position')}</div>
   <p class="sub">Volatility over the last 3 months: ${fmt.pct(r.vol,0)}. These odds come from every S&P 500 stock in the same volatility group, 2013–2025.
   They size risk; they don't predict direction (calm and wild stocks earned about the same return per unit of risk).</p>`}
  <h3 class="sub">Piotroski F-score: ${r.fscore??'–'}/9</h3><div class="fs">${tests}</div>
  <h3 class="sub" style="margin-top:12px">Price & trend</h3><div class="grid3">
   ${M('12-1 month',fmt.spct(r.r12_1),'skips last month')}${M('6 months',fmt.spct(r.r6))}${M('1 month',fmt.spct(r.r1))}
   ${M('vs 200-day',fmt.spct(r.vs_sma200))}${M('Off 52w high',fmt.spct(r.off_high))}${M('vs sector ETF 6m',fmt.spct(r.rs6_sector))}${M('Volatility',fmt.pct(r.vol,0),'3-month, annualised')}</div>
  <div class="cols">${spark(r.spark,'Price, last 12 months')}${spark(r.eps_hist,'EPS, trailing 12 months, by quarter')}</div>
  ${spark(revh,'Revenue, trailing 12 months ($B)')}
  <p class="sub">Source: SEC EDGAR filings (point-in-time) and Yahoo end-of-day prices. Growth figures are trailing, not analyst forecasts.</p>`;
  $('#dlg').classList.add('open');
}
function init(){
  const secs=[...new Set(S.map(r=>r.sector))].sort();
  $('#sector').innerHTML='<option value="">All sectors</option>'+secs.map(s=>`<option>${s}</option>`).join('');
  $('#presets').innerHTML=Object.entries(PRESETS).map(([k,p])=>`<button class="btn ${k==='all'?'on':''}" data-p="${k}">${p.label}</button>`).join('');
  document.querySelectorAll('#presets .btn').forEach(b=>b.onclick=()=>{state.preset=b.dataset.p;
    document.querySelectorAll('#presets .btn').forEach(x=>x.classList.toggle('on',x===b)); draw();});
  $('#sector').onchange=e=>{state.sector=e.target.value;draw()};
  $('#q').oninput=e=>{state.q=e.target.value.toLowerCase().trim();draw()};
  $('#tail').onchange=e=>{state.tail=e.target.checked;draw()};
  $('#noloss').onchange=e=>{state.noloss=e.target.checked;draw()};
  $('#calm').onchange=e=>{state.calm=e.target.checked;draw()};
  $('#dlg').onclick=e=>{if(e.target.id==='dlg')e.target.classList.remove('open')};
  document.addEventListener('keydown',e=>{if(e.key==='Escape')$('#dlg').classList.remove('open')});
  draw();
}
init();
"""


def backtest_html():
    from pathlib import Path
    f = Path(__file__).resolve().parents[3] / "ACRS2_Stock_Backtest.json"
    if not f.exists():
        return ""
    import json as _j
    R = _j.loads(f.read_text())
    c = R["composite"]
    pc = lambda v, s=False: (f"{v*100:+.1f}%" if s else f"{v*100:.1f}%").replace("-", "−")
    q = c["quintiles_ann"]
    mx = max(q.values())
    bars = "".join(f'<div class="hr"><span class="hl">{k}{" (lowest score)" if k=="Q1" else " (highest score)" if k=="Q5" else ""}</span>'
                   f'<span class="ht" style="background:none"><i class="pos" style="left:0;width:{v/mx*100:.0f}%"></i></span>'
                   f'<span class="hv">{pc(v)}</span></div>' for k, v in q.items())
    per = "".join(f"<tr><td class='l'>{p['period']}</td><td class='{'p' if p['excess_ann']>0 else 'n'}'>{pc(p['excess_ann'],True)}</td>"
                  f"<td>{p['excess_t']:.1f}</td><td>{p['ic']:+.3f}</td><td>{p['missing_names']:.0f}</td></tr>" for p in R["periods"])
    pil = "".join(f"<tr><td class='l'>{k.title()}</td><td class='{'p' if v['excess_ann']>0 else 'n'}'>{pc(v['excess_ann'],True)}</td>"
                  f"<td>{v['excess_t']:.1f}</td><td>{v['ic']:+.3f}</td></tr>" for k, v in R["pillars"].items())
    lo, mid, hi = c["excess_ci90"]
    return f"""<section><h2>Does the score pick winners? Backtest result</h2>
<div class="verdict" style="border-left-color:var(--neg)"><p><b>No. The composite score has shown no edge.</b> At each month-end from {R['start'][:7]} to {R['end'][:7]}
({R['months']} months, about {c['avg_names']:.0f} stocks a month), the score was rebuilt from only what was known then: filings already filed, prices up to that day,
and only stocks already in the index. The top 20% then made <b>{pc(c['top_net_ann'])}</b> a year after costs, against <b>{pc(c['universe_ann'])}</b> for
all stocks equally weighted. That's {pc(c['excess_ann_arith'],True)} a year (90% range {pc(lo,True)} to {pc(hi,True)}), and it beat the average in
{c['months_top_beats']*100:.0f}% of months, a coin flip. The score's rank correlation with next month's return is {c['ic_mean']:+.3f}, effectively zero.</p>
<p>The test itself was checked: fed the actual future returns, it ranks perfectly, and historical P/Es match what the stocks really traded at.
The pass criteria were written down before the run (experiments.json, trial 4), and the score was not re-weighted after seeing the result.</p></div>
<div class="cols" style="margin-top:14px"><div><h3 class="sub">Yearly return by score quintile</h3><div class="hb">{bars}</div>
<p class="sub">If the score worked, these would rise from Q1 to Q5. They don't, and the lowest-scored stocks did best.</p></div>
<div><h3 class="sub">By period</h3><div class="tw"><table><thead><tr><th class="l">Period</th><th>Top 20% vs all</th><th>t-stat</th><th>Rank corr.</th><th>Missing names</th></tr></thead><tbody>{per}</tbody></table></div>
<h3 class="sub" style="margin-top:12px">Each pillar on its own</h3><div class="tw"><table><thead><tr><th class="l">Pillar</th><th>Top 20% vs all</th><th>t-stat</th><th>Rank corr.</th></tr></thead><tbody>{pil}</tbody></table></div></div></div>
<p class="sub">"Missing names" counts companies that were in the index then but have since left it. The data can't include them. Results are no better in 2024–26, when few are missing, so that gap isn't hiding an edge.
A t-stat needs to be about 2 or more before a result is worth trusting.</p>
<div class="note"><b>How to use this page, then.</b> The numbers on each card are accurate (checked against an independent broker feed). Use it as a research tool to understand
a company you are already looking at. Don't buy the top of the score list expecting it to beat the market.</div></section>"""


def render(B, rotation):
    sec_chips = []
    for etf, info in rotation.get("sectors", {}).items():
        cls = "held" if etf in rotation.get("held", []) else ("up" if etf in rotation.get("eligible", []) else "down")
        lab = {"held": "held", "up": "uptrend", "down": "downtrend"}[cls]
        rs = info.get("rs3")
        rs_s = "–" if rs is None else f"{rs*100:+.1f}%".replace("-", "−")
        sec_chips.append(f'<span class="chipS {cls}"><b>{etf}</b> {info["name"]} · {rs_s} · {lab}</span>')
    data = json.dumps(B, separators=(",", ":"), default=str).replace("</", "<\\/")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ACRS2 Stock Lab</title><style>{CSS}</style></head><body><main>
<h1>ACRS2 · Stock Lab</h1>
<div class="sub">Prices as of the {B['as_of']} close · fundamentals from SEC filings known by that date · {B['coverage']} of {B['n']} S&P 500 stocks with usable filings · not investment advice · <a href="ACRS2_Report.html">rotation report →</a> · <a href="ACRS2_Insiders.html">insider ledger →</a></div>

<section><h2>Where the money is flowing (from the rotation board)</h2>
<p class="lead">US sector ETFs: 3-month strength vs ACWI, and whether ACRS2 holds the sector, it is in an uptrend, or it is in a downtrend. Use it to decide where to look. Stocks carry it as a flag.</p>
<div class="bar">{''.join(sec_chips)}</div></section>

<section><h2>Screens</h2>
<div class="bar" id="presets"></div><div class="preset-note" id="pnote"></div>
<div class="bar"><select id="sector" aria-label="Sector"></select><input id="q" type="search" placeholder="Search ticker, name, industry" aria-label="Search">
<label class="tg"><input type="checkbox" id="tail"> Sector in uptrend only</label><label class="tg"><input type="checkbox" id="noloss"> Profitable only</label><label class="tg"><input type="checkbox" id="calm"> Hide high crash risk</label>
<span class="sub" id="count"></span></div>
<p class="sub">Click a column to sort. Click a row for the full stock card. Pillar bars show the percentile within the stock's own sector, so a bank is compared with banks and software with software.</p>
<div id="tbl" class="tw"></div></section>

{backtest_html()}

<section><h2>What the numbers mean</h2><dl class="def">
<dt>P/E</dt><dd>Price ÷ diluted EPS over the last four reported quarters.</dd>
<dt>PEG</dt><dd>P/E ÷ EPS growth in percent. Growth is the 3-year compound annual growth of trailing EPS, capped at 50%/yr, because growth off a tiny base year explodes and doesn't persist. Below 1 means the price is low relative to growth (Peter Lynch's rule of thumb).</dd>
<dt>PEGY</dt><dd>P/E ÷ (growth % + dividend yield %). It credits dividend payers, which a plain PEG ignores. Below 1 is attractive. It needs positive earnings and positive growth plus yield.</dd>
<dt>EV/EBIT</dt><dd>(Market cap + debt − cash) ÷ operating income. It is capital-structure neutral, so it compares a leveraged company fairly with a cash-rich one. Not shown for financials.</dd>
<dt>FCF yield</dt><dd>(Operating cash flow − capex) ÷ market cap. Cash the business actually generates per dollar of price.</dd>
<dt>Shareholder yield</dt><dd>(Dividends + buybacks) ÷ market cap.</dd>
<dt>ROA</dt><dd>Net income ÷ total assets. How efficiently the company uses all its capital, debt and equity alike. Useful for comparing within capital-intensive sectors.</dd>
<dt>F-score</dt><dd>Piotroski's 9 pass/fail tests: profitability, cash flow, leverage, liquidity, dilution, margin and asset turnover trends. 8–9 is strong, 0–3 is weak.</dd>
<dt>Accruals</dt><dd>(Net income − operating cash flow) ÷ assets. High values mean profits not backed by cash, a classic warning sign.</dd>
<dt>12-1 month</dt><dd>12-month price return, skipping the most recent month. This is the standard momentum measure, because the last month tends to reverse.</dd>
<dt>Crash risk</dt><dd>The share of S&P 500 stocks in the same volatility group (by 3-month price swings, split into fifths each month) that fell 30% or more from a peak within the next 12 months, 2013–2025. It held in every year and in rising and falling markets. It's the most reliable pattern found here, but it measures how hard a stock can fall, not whether it will rise. Companies that went bust or left the index aren't in the data, so the true odds for the wildest stocks are, if anything, higher.</dd>
<dt>Equal-risk size</dt><dd>Median volatility ÷ this stock's volatility. Holding each position at this multiple of your normal size gives every position about the same day-to-day risk.</dd>
<dt>Pillars</dt><dd><b>Value</b>: earnings yield, FCF yield, EV/EBIT, PEGY (P/B for financials). <b>Quality</b>: ROE, margin, F-score, leverage, accruals. <b>Growth</b>: EPS and revenue growth over 1 and 3 years. <b>Momentum</b>: 12-1 month, 6-month return vs sector ETF, distance from the 200-day. Each is a percentile within the sector. Score = the average of the four.</dd>
</dl>
<div class="note" style="margin-top:14px"><b>Read this before trusting the score.</b>
<ul style="margin:.4em 0 0;padding-left:20px">
<li><b>The composite score was backtested and showed no edge</b> (see above). Treat it as a summary of the card, not as a buy signal.</li>
<li><b>Growth is trailing, not forward.</b> Analyst estimates need a paid data feed. Trailing growth can flatter a company whose best years are behind it.</li>
<li><b>Data limitations.</b> Companies that report unusually (multi-class shares, insurers, REITs where FFO matters more than EPS) can show odd ratios. Check the card before acting. Banks have no EV/EBIT, FCF yield or gross margin.</li>
<li><b>The universe is today's S&P 500.</b> The backtest only includes each stock from its index entry date. Companies that have since left the index aren't available.</li>
</ul></div></section>

<div id="dlg" role="dialog" aria-modal="true"><div id="card"></div></div>
<footer>ACRS2 Stock Lab · rebuilt by <code>python -m acrs2.stocks</code> · not investment advice</footer>
</main><script>{JS.replace('__DATA__', data)}</script></body></html>"""
