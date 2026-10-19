"""Offline interactive report for the fixed NN comparison; no remote assets."""
import html
import json
from pathlib import Path
import pandas as pd
from plotly.offline import get_plotlyjs
import common as c


def main():
    out=c.WORK/'results'
    summary=json.loads((out/'summary.json').read_text())
    table=pd.read_csv(out/'portfolio_summary.csv')
    monthly=pd.read_csv(out/'monthly.csv')
    contrasts=pd.read_csv(out/'contrasts.csv')
    ranks=pd.read_csv(out/'rank_diagnostics.csv')
    audit=json.loads((out/'audit.json').read_text())
    models=['canonical_12m','soft_12m','soft_3m','soft_1m','rank_12m','rank_3m','rank_1m','warm_1m']
    names={'canonical_12m':'Original annual v6d','soft_12m':'Matched annual / soft stopping',
           'soft_3m':'Matched quarterly / soft stopping','soft_1m':'Matched monthly / soft stopping',
           'rank_12m':'Matched annual / rank stopping','rank_3m':'Matched quarterly / rank stopping',
           'rank_1m':'Matched monthly / rank stopping','warm_1m':'Monthly / prior weights'}
    rules={'equal8':'Eight equal-weight holdings','mild8':'Mild rank weights / eight holdings',
           'steep8':'Strong rank weights / eight holdings','broad16':'Tapered rank weights / sixteen holdings',
           'invvol8':'Gentle inverse-volatility / eight holdings'}
    cols=['book','mean_ann_pct','paired_ann_pct','ir','tracking_error_pct','max_relative_drawdown_pct','simultaneous_low','simultaneous_high','historical_gate_pass']
    display=table[cols].copy()
    display.columns=['Portfolio','Active %/yr','Gap pp/yr','IR','Tracking error %','Relative drawdown %','Simultaneous low','Simultaneous high','Gate passed']
    all_table=display.to_html(index=False,float_format=lambda v:f'{v:.2f}',classes='results-table',border=0,na_rep='Reference')
    mech=contrasts[contrasts.contrast.str.startswith('mechanism: ')][['contrast','mean_ann_pct','nw_t','bootstrap_low','bootstrap_high','simultaneous_low','simultaneous_high']].copy()
    mech.columns=['Contrast','Gap pp/yr','NW t','Ordinary low','Ordinary high','Simultaneous low','Simultaneous high']
    mech_table=mech.to_html(index=False,float_format=lambda v:f'{v:.2f}',classes='results-table',border=0)
    rank_table=ranks.to_html(index=False,float_format=lambda v:f'{v:.4f}',classes='results-table',border=0)
    by_book=table.set_index('book');by_contrast=contrasts.set_index('contrast')
    cadence=by_contrast.loc['mechanism: soft_1m/equal8 minus soft_12m/equal8']
    rank_gap=by_contrast.loc['mechanism: rank_1m/equal8 minus soft_1m/equal8'].mean_ann_pct
    warm_gap=by_contrast.loc['mechanism: warm_1m/equal8 minus soft_1m/equal8'].mean_ann_pct
    original=by_book.loc['canonical_12m/equal8'];steep=by_book.loc['canonical_12m/steep8']
    findings=f'''<h2>Findings</h2>
<p><strong>Cadence:</strong> matched annual, quarterly and monthly equal-weight books earned {by_book.loc['soft_12m/equal8'].mean_ann_pct:.2f}%, {by_book.loc['soft_3m/equal8'].mean_ann_pct:.2f}% and {by_book.loc['soft_1m/equal8'].mean_ann_pct:.2f}% gross active return per year. Monthly minus matched annual was {cadence.mean_ann_pct:+.2f}pp/year, with a simultaneous 95% interval of [{cadence.simultaneous_low:.2f}, {cadence.simultaneous_high:.2f}]. More frequent fitting did not show a statistically established benefit.</p>
<p><strong>Stopping and warm starts:</strong> monthly rank-based stopping added {rank_gap:+.2f}pp/year versus monthly soft stopping; warm starting changed it by {warm_gap:+.2f}pp/year. Neither comparison established an improvement.</p>
<p><strong>Weighting:</strong> strong rank weights on the original annual model raised active return from {original.mean_ann_pct:.2f}% to {steep.mean_ann_pct:.2f}%, but tracking error rose from {original.tracking_error_pct:.2f}% to {steep.tracking_error_pct:.2f}% and information ratio fell from {original.ir:.3f} to {steep.ir:.3f}. The improvement interval includes zero.</p>
<p><strong>Important sensitivity:</strong> the original annual control earned {original.mean_ann_pct:.2f}% versus {by_book.loc['soft_12m/equal8'].mean_ann_pct:.2f}% for annual fits using the new fixed validation assignments and date-indexed seeds. That difference is not a cadence effect. The controlled cadence comparisons must be read separately from comparisons against the original recipe.</p>'''
    data={key:g.sort_values('date')[['date','returns','benchmark','active']].to_dict('list') for key,g in monthly.groupby('book')}
    stats=json.loads(table.to_json(orient='records'))
    verdict='Historical WATCH; forward confirmation required' if summary['historical_verdict']=='WATCH' else 'No alternative cleared the registered improvement gate'
    downloads=['portfolio_summary.csv','contrasts.csv','monthly.csv','annual.csv','eras.csv','draw_robustness.csv','rank_diagnostics.csv','update_diagnostics.csv','sensitivities.csv','holdings.csv','audit.json','summary.json','PREREG.md','CLARIFICATIONS.md']
    links=' '.join(f'<a href="{f}">{html.escape(f)}</a>' for f in downloads)
    options=''.join(f'<option value="{k}" {"selected" if k=="soft_1m" else ""}>{v}</option>' for k,v in names.items())
    roptions=''.join(f'<option value="{k}">{v}</option>' for k,v in rules.items())
    page='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NN refit frequency and portfolio construction</title>
<link rel="icon" href="data:,">
<style>
*{box-sizing:border-box}body{margin:0;background:#fff;color:#202526;font:15px/1.55 system-ui,-apple-system,sans-serif;letter-spacing:0}main{max-width:1200px;margin:auto;padding:32px 24px 60px}header{border-bottom:2px solid #166b60;padding-bottom:20px}h1{font-size:30px;line-height:1.2;margin:6px 0 14px}h2{font-size:22px;margin:32px 0 12px}p{max-width:960px;margin:12px 0}.eyebrow{font-size:12px;font-weight:650;color:#536665;text-transform:uppercase}.verdict{font-size:19px;font-weight:650;color:#166b60}.controls{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin:24px 0}label{font-weight:600;display:block}select{display:block;width:100%;min-height:42px;border:1px solid #a7b5b4;border-radius:4px;background:white;font:inherit;margin-top:6px;padding:8px;color:#202526}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;border-top:1px solid #d3dada;border-bottom:1px solid #d3dada;padding:18px 0}.metrics strong{display:block;font-size:24px;font-weight:650}.metrics span{font-size:13px;color:#536665}.chart{width:100%;height:370px;margin:14px 0}.scroll{overflow-x:auto;width:100%;border-top:1px solid #d3dada;border-bottom:1px solid #d3dada}.results-table{border-collapse:collapse;min-width:760px;width:100%;font-size:13px}.results-table th,.results-table td{text-align:right;padding:10px 12px;border-bottom:1px solid #e2e6e5;white-space:nowrap}.results-table th:first-child,.results-table td:first-child{text-align:left}.results-table th{background:#eff4f3;font-weight:650}.note{color:#536665;font-size:13px}details{margin:22px 0}summary{font-weight:650;cursor:pointer}a{color:#096b74;text-underline-offset:3px}.links{display:flex;gap:10px 22px;flex-wrap:wrap}.links a{overflow-wrap:anywhere}footer{border-top:1px solid #d3dada;margin-top:32px;padding-top:18px;font-size:13px;color:#536665}@media(max-width:600px){main{padding:22px 14px}h1{font-size:25px}.controls{grid-template-columns:1fr;gap:12px}.metrics{grid-template-columns:1fr 1fr}.metrics strong{font-size:22px}.chart{height:330px}}
</style><script>__PLOTLY__</script></head><body><main>
<header><div class="eyebrow">M_20261019_001 / Frozen v6d inputs / Local CPU</div>
<h1>NN refit frequency and portfolio construction</h1>
<p class="verdict">__VERDICT__</p>
<p>February 2005-September 2026 · 260 months · 72,090 fitted networks · 40 portfolios · 77 registered comparisons</p>
<p class="note">Gross historical returns. The universe follows the frozen inception schedule: 32, then 33, then 34 countries. No production adoption.</p></header>
<section><h2>Matched portfolio comparison</h2><div class="controls"><label>Model<select id="model">__OPTIONS__</select></label><label>Portfolio rule<select id="rule">__ROPTIONS__</select></label></div>
<div class="metrics"><div><strong id="active"></strong><span>Annual active return</span></div><div><strong id="gap"></strong><span>Gap versus original annual NN</span></div><div><strong id="ir"></strong><span>Information ratio</span></div><div><strong id="ci"></strong><span>Simultaneous 95% gap interval</span></div></div>
<div id="absolute" class="chart"></div><div id="relative" class="chart"></div>
<p class="note">Wealth begins at 100; relative performance begins at zero. The original annual NN is the same comparator in every view. A higher raw return may come with greater active risk.</p></section>
<section>__FINDINGS__</section>
<section><h2>What each comparison identifies</h2><p>Annual, quarterly and monthly schedules reuse the same fitted models at shared origins. Soft and rank stopping share initialization seeds, MSE training and permanent validation assignments. The warm-start model begins from the prior month's weights with a fresh optimizer; those weights retain information beyond the nominal 60-month window.</p>
<p>Weighting rules use the same scores. The first, second, third and fifth rules also share the same eight-name held set; the broader rule tapers across sixteen ranks. Rank IC measures ordering across the eligible universe and does not replace portfolio-return evidence.</p></section>
<section><h2>All fixed portfolio results</h2><div class="scroll">__ALL_TABLE__</div><p class="note">These are fixed alternatives, not a selected best backtest. The registered gate requires at least +0.50pp/year, a positive simultaneous lower bound, and draw/era robustness.</p></section>
<details><summary>Cadence, stopping metric and weighting contrasts</summary><p class="note">Ordinary intervals are descriptive. Simultaneous intervals cover the full registered family of 77 paired comparisons using a 12-month circular block bootstrap.</p><div class="scroll">__MECH_TABLE__</div></details>
<details><summary>Rank diagnostics</summary><div class="scroll">__RANK_TABLE__</div></details>
<section><h2>Validation and scope</h2><p>The full canonical v6d replay matched the recorded 3.119540% annual active return with identical portfolio returns. __CHECKS__ independent post-run checks passed. Source/input hashes, shared origins, all fit records, saved warm-start ancestry, portfolio arithmetic and statistical intervals were checked.</p>
<p>These are known historical outcomes on revised and previously screened inputs, not an untouched holdout. Index close-to-close results do not establish executable ETF performance. The recent 145-month window and seed/era robustness are reported separately in the downloads. Forward timestamped confirmation has not been run.</p></section>
<section><h2>Evidence</h2><div class="links">__LINKS__</div></section>
<footer>Training and analysis are isolated under ASADO experiment storage. Turnover is reported as a diagnostic and is never deducted or used as a research gate.</footer>
</main><script>
const books=__DATA__, rows=__STATS__, names=__NAMES__;
const baseline=books['canonical_12m/equal8'];
function wealth(x){let z=100;return [100,...x.map(v=>(z*=1+v))]}
function dates(x){const d=new Date(x[0]+'T00:00:00Z');d.setUTCMonth(d.getUTCMonth()-1);return [d.toISOString().slice(0,10),...x]}
function baseLayout(title,y){return {title:{text:title,font:{size:16},x:0},paper_bgcolor:'#fff',plot_bgcolor:'#fff',font:{family:'system-ui',color:'#202526'},margin:{l:52,r:18,t:48,b:110},xaxis:{type:'date',gridcolor:'#edf0ef'},yaxis:{title:{text:y},gridcolor:'#edf0ef',zerolinecolor:'#a7b5b4'},legend:{orientation:'h',x:0,y:-.22,yanchor:'top',font:{size:11}},hovermode:'x unified',autosize:true}}
function update(){const model=document.getElementById('model').value,rule=document.getElementById('rule').value,key=model+'/'+rule,b=books[key],row=rows.find(r=>r.book===key),x=dates(b.date);
document.getElementById('active').textContent=row.mean_ann_pct.toFixed(2)+'%';document.getElementById('gap').textContent=(row.paired_ann_pct>=0?'+':'')+row.paired_ann_pct.toFixed(2)+' pp';document.getElementById('ir').textContent=row.ir.toFixed(2);document.getElementById('ci').textContent=row.simultaneous_low==null?'Reference':row.simultaneous_low.toFixed(2)+' to '+row.simultaneous_high.toFixed(2);
const chosen=wealth(b.returns),ref=wealth(baseline.returns),bench=wealth(b.benchmark),line=(name,y,color)=>({type:'scatter',mode:'lines',name,x,y,line:{color,width:2}});
Plotly.react('absolute',[line('Selected portfolio',chosen,'#168675'),line('Original annual NN',ref,'#9b4472'),line('Equal-weight benchmark',bench,'#737a7b')],baseLayout('Portfolio wealth','Initial wealth = 100'),{responsive:true,displayModeBar:false});
Plotly.react('relative',[line('Selected / benchmark',chosen.map((v,i)=>(v/bench[i]-1)*100),'#168675'),line('Original NN / benchmark',ref.map((v,i)=>(v/bench[i]-1)*100),'#9b4472')],baseLayout('Cumulative relative performance','Relative return %'),{responsive:true,displayModeBar:false});}
document.getElementById('model').addEventListener('change',update);document.getElementById('rule').addEventListener('change',update);update();
</script></body></html>'''
    replacements={'__PLOTLY__':get_plotlyjs(),'__VERDICT__':html.escape(verdict),'__OPTIONS__':options,'__ROPTIONS__':roptions,
                  '__ALL_TABLE__':all_table,'__MECH_TABLE__':mech_table,'__RANK_TABLE__':rank_table,
                  '__CHECKS__':str(audit['passed']),'__LINKS__':links,'__DATA__':json.dumps(data),
                  '__STATS__':json.dumps(stats),'__NAMES__':json.dumps(names),'__FINDINGS__':findings}
    for key,value in replacements.items():page=page.replace(key,value)
    (out/'report.html').write_text(page)
    selected=table[table.book.isin(['canonical_12m/equal8','soft_12m/equal8','soft_3m/equal8','soft_1m/equal8','rank_1m/equal8','warm_1m/equal8'])]
    rows='\n'.join(f"| {r.book} | {r.mean_ann_pct:.3f} | {r.paired_ann_pct:+.3f} | {r.ir:.3f} |" for r in selected.itertuples())
    text=f'''# NN cadence, stopping metric and weights

Trial {summary['registration']}. Historical verdict: **{summary['historical_verdict']}**.
Gate-clearing alternatives: {', '.join(summary['passed_books']) or 'none'}.
No forward confirmation or production adoption.

## Findings

- Monthly versus matched annual: {cadence.mean_ann_pct:+.3f}pp/year; simultaneous95% CI [{cadence.simultaneous_low:.3f},{cadence.simultaneous_high:.3f}]. No established benefit.
- Rank-IC stopping versus soft stopping at monthly cadence: {rank_gap:+.3f}pp/year; not established.
- Warm versus fresh monthly fitting: {warm_gap:+.3f}pp/year; not established.
- Strong rank weights on original annual scores: active return {original.mean_ann_pct:.3f}% to {steep.mean_ann_pct:.3f}%, tracking error {original.tracking_error_pct:.3f}% to {steep.tracking_error_pct:.3f}%, IR {original.ir:.3f} to {steep.ir:.3f}; paired interval includes zero.
- Original annual versus matched annual differs in validation assignment and random seeds, not cadence. Its large return difference is a sensitivity warning, not evidence about refit frequency.

## Full matched history

February2005-September2026,260 months; eligibility32/33/34 follows frozen inception.

| Model / rule | Gross active %/yr | Gap vs canonical pp/yr | IR |
|---|---:|---:|---:|
{rows}

All40 books and77 paired comparisons are reported, including multiplicity-adjusted
intervals, in portfolio_summary.csv and contrasts.csv. Do not treat the highest
historical cell as a validated winner. Seeds, split membership and fitted models at
shared origins are controlled. Warm starts have a longer effective memory than60 months.

Full canonical baseline reproduced3.1195401358056496% with identical portfolio returns.
Independent post-run audit passed{audit['passed']} checks; preflight and browser evidence
are separate files. All72090 fits, complete90-member ensembles and warm parent hashes
are accounted for. Gross results only; turnover is diagnostic, not a penalty.

Known historical outcomes, revised data, prior factor screening, survivor universe and
index-close execution marks limit prospective and executable-alpha claims.

See report.html, annual.csv, eras.csv, draw_robustness.csv, rank_diagnostics.csv,
sensitivities.csv, holdings.csv and the registered PREREG.md / CLARIFICATIONS.md.
'''
    (out/'RESULTS.md').write_text(text)
    print(out/'report.html')


if __name__=='__main__':main()
