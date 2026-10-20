"""Offline report for corrected, audited NN comparisons."""
import html
import gzip
import json
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
import matched as m

LABELS={'equal8':'Equal eight','strong8':'Strong rank eight','combined':'Combined with incumbents',
        'challenger_only':'Challenger-only selector','s1_overall':'Existing: overall selector','s2_overall':'Retrained: overall selector'}
for prefix,title in [('s1','Existing'),('s2','Retrained'),('mse','MSE checkpoint control')]:
    for family in m.c.FAMILIES:
        LABELS[prefix+'_'+family]=title+' '+{'softmax':'softmax','sparsemax':'sparsemax','entmax':'entmax 1.5','positive':'calibrated edge' if prefix=='s1' else 'positive part'}[family]
COLORS=['#20262d','#005caa','#c44249','#05876b','#ad6a06','#7755a3','#308bba','#b84f8a','#65852f','#dd7849','#6b7780']


def table(df):return '<div class="table-scroll">'+df.to_html(index=False,border=0,classes='data',escape=True)+'</div>'


def performance(frame):
    frame=frame.sort_values('cagr_pct',ascending=False)
    primary_arm=frame.arm.iloc[0]=='fresh'
    return table(pd.DataFrame({'Portfolio':frame.book.map(LABELS),
                               'Role':['Control' if k in ['equal8','strong8'] else 'Primary' if primary_arm and k in m.PRIMARY else 'Secondary' for k in frame.book],
                               'CAGR':[f'{x:.2f}%' for x in frame.cagr_pct],
                               'Total return':[f'{x:,.1f}%' for x in frame.total_return_pct],
                               '$1 becomes':[f'${x:.3f}' for x in frame.ending_wealth],
                               'vs Equal 8':[f'{x:+.2f} pp' for x in frame.gap_vs_equal8_pp],
                               'vs Strong 8':[f'{x:+.2f} pp' for x in frame.gap_vs_strong8_pp],
                               'Mean names':[f'{x:.1f}' for x in frame.mean_held]}))


def plot(monthly,arm,relative=False):
    names=m.PRIMARY if relative else ['equal8','strong8']+m.PRIMARY
    frame=monthly[(monthly['case']=='pooled90')&(monthly.arm==arm)]
    control=frame[frame.book=='strong8'].returns.to_numpy()
    fig=go.Figure()
    for j,name in enumerate(names):
        rows=frame[frame.book==name];wealth=np.cumprod(1+rows.returns.to_numpy())
        if relative:wealth/=np.cumprod(1+control)
        index=j+2 if relative else j
        fig.add_trace(go.Scatter(x=rows.date,y=wealth,name=LABELS[name],line=dict(color=COLORS[index],width=3 if name in ['equal8','strong8','combined'] else 1.5)))
    if relative:fig.add_hline(y=1,line_dash='dot',line_color='#20262d')
    fig.update_layout(template='plotly_white',height=540,margin=dict(l=55,r=18,t=22,b=130),
                      font=dict(family='Arial',size=12),legend=dict(orientation='h',x=0,y=-.17,font=dict(size=10)),
                      yaxis_title='Wealth / matched strong rank eight' if relative else 'Growth of $1',
                      hovermode='x unified',paper_bgcolor='white',plot_bgcolor='white')
    return fig.to_html(full_html=False,include_plotlyjs=False,div_id=arm+('_relative' if relative else '_wealth'),
                       config={'responsive':True,'displaylogo':False,'scrollZoom':False})


def main():
    out=m.WORK/'results'
    result=json.loads((out/'summary.json').read_text());audit=json.loads((out/'numeric_validation.json').read_text())
    assert audit['status']=='passed'
    frame=pd.read_csv(out/'portfolio_summary.csv');monthly=pd.read_csv(out/'monthly.csv')
    refs=pd.read_csv(out/'original_references.csv');contrasts=pd.read_csv(out/'contrasts.csv')
    era=pd.read_csv(out/'era_returns.csv')
    pooled=frame[frame['case']=='pooled90'];reference=refs[refs['case']=='pooled90'].set_index('book')
    fresh=pooled[pooled.arm=='fresh'].set_index('book');retained=pooled[pooled.arm=='retained8'].set_index('book')
    baseline=table(pd.DataFrame({'Weights':['Equal eight','Strong rank eight'],
                                 'Original raw / fresh':[f'{reference.loc["raw_fresh_"+k,"cagr_pct"]:.2f}%' for k in ['equal8','strong8']],
                                 'Normalized / fresh':[f'{fresh.loc[k,"cagr_pct"]:.2f}%' for k in ['equal8','strong8']],
                                 'Original raw / retained':[f'{reference.loc["raw_retained8_"+k,"cagr_pct"]:.2f}%' for k in ['equal8','strong8']],
                                 'Normalized / retained':[f'{retained.loc[k,"cagr_pct"]:.2f}%' for k in ['equal8','strong8']]}))
    paired=[]
    for arm in m.ARMS:
        sub=pooled[pooled.arm==arm].set_index('book')
        for f in m.c.FAMILIES:
            base=sub.loc['mse_'+f,'cagr_pct'];direct=sub.loc['s2_'+f,'cagr_pct']
            paired.append({'Holding convention':arm,'Family':f,'MSE trained / growth stopped':f'{base:.2f}%',
                           'Direct growth fine-tune':f'{direct:.2f}%','Direct minus MSE':f'{direct-base:+.2f} pp'})
    intervals=contrasts.copy()
    intervals['Portfolio']=intervals.book.map(LABELS)
    intervals['Control']=[a+' / '+LABELS[b] for a,b in zip(intervals.control_arm,intervals.control)]
    intervals['CAGR gap']=[f'{x:+.2f} pp' for x in intervals.cagr_gap_pp]
    intervals['Simultaneous 95% interval']=[f'[{lo:+.2f}, {hi:+.2f}]' for lo,hi in zip(intervals.simultaneous_low,intervals.simultaneous_high)]
    intervaltable=table(intervals[['arm','Portfolio','Control','CAGR gap','Simultaneous 95% interval']])
    robustness=[]
    for arm in m.ARMS:
        sub=frame[frame.arm==arm].pivot(index='book',columns='case',values='cagr_pct')
        sub=sub.reindex(['equal8','strong8']+m.PRIMARY+['s1_overall','s2_overall','challenger_only'])
        sub=sub.map(lambda v:f'{v:.2f}%');sub.index=sub.index.map(LABELS)
        robustness.append(f'<h3>{"Fresh monthly" if arm=="fresh" else "Retained basket"}</h3>'+table(sub.reset_index().rename(columns={'book':'Portfolio'})))
    eratables=[]
    for arm in m.ARMS:
        e=era[(era['case']=='pooled90')&(era.arm==arm)&(era.period.isin(['first88','last88','2020plus']))]
        e=e.pivot(index='book',columns='period',values='cagr_pct').reindex(['equal8','strong8']+m.PRIMARY)
        e=e.map(lambda v:f'{v:.2f}%');e.index=e.index.map(LABELS)
        eratables.append(f'<h3>{"Fresh monthly" if arm=="fresh" else "Retained basket"}</h3>'+table(e.reset_index().rename(columns={'book':'Portfolio'})))
    passed=result['inference']['historical_matched_pass']
    finding='A fresh policy clears the matched historical comparison' if passed else 'No fresh policy clears the matched improvement test'
    for name in ['monthly.csv','candidate_monthly.csv','choices.json','fit_accounting.json','era_returns.csv']:
        (out/(name+'.gz')).write_bytes(gzip.compress((out/name).read_bytes(),compresslevel=6,mtime=0))
    all_weights=np.load(out/'weights.npz',allow_pickle=False)
    np.savez_compressed(out/'weights_pooled.npz',**{k:all_weights[k] for k in all_weights.files if k.startswith('pooled90_') or k in ['realized','eligible','dates','countries','candidate_ids','book_ids']})
    links=['portfolio_summary.csv','original_references.csv','monthly.csv.gz','candidate_monthly.csv.gz','choices.json.gz',
           'contrasts.csv','era_returns.csv.gz','weights_pooled.npz','normalized_scores.npz','fit_accounting.json.gz',
           'numeric_validation.json','summary.json','PREREG.md','manifest.json','preflight.json']
    text=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Corrected NN allocation comparison</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:white;color:#20262d;font:15px/1.55 Arial,sans-serif;letter-spacing:0}}
main{{max-width:1280px;margin:auto;padding:26px 28px 60px}}header{{border-bottom:3px solid #087d68;padding-bottom:18px}}
h1{{font-size:30px;line-height:1.2;margin:8px 0 12px}}h2{{font-size:22px;margin:30px 0 10px}}h3{{font-size:17px;margin:20px 0 10px}}
p{{max-width:1100px}}.subtle{{color:#58616b}}.status{{font-size:12px;color:#006952;font-weight:bold}}
section{{padding-bottom:24px;border-bottom:1px solid #dce1e5}}.facts{{display:flex;gap:20px;flex-wrap:wrap;padding:18px 0;border-bottom:1px solid #cbd2d8}}
.facts strong{{font-size:24px;display:block}}.facts span{{font-size:12px}}a{{color:#005caa}}.table-scroll{{width:100%;overflow-x:auto;margin:12px 0}}
table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{padding:10px 11px;border-bottom:1px solid #dfe5e8;text-align:right;white-space:nowrap}}
th{{background:#eef3f5}}th:first-child,td:first-child{{text-align:left}}tbody tr:nth-child(even){{background:#fafcfc}}
.downloads{{display:flex;flex-wrap:wrap;gap:12px 18px}}details{{margin:18px 0}}summary{{cursor:pointer;font-weight:bold}}
.note{{border-left:3px solid #a54a31;padding-left:14px}}.js-plotly-plot{{width:100%;min-width:0}}
@media(max-width:640px){{main{{padding:17px 12px 40px}}h1{{font-size:25px}}h2{{font-size:20px}}th,td{{padding:9px}}.facts{{gap:16px}}}}
</style><script>{get_plotlyjs()}</script></head><body><main>
<header><div class="status">CORRECTED COMPARISON | HISTORICAL RESEARCH</div><h1>Corrected NN allocation comparison</h1>
<p>{finding}</p><p class="subtle">{result['experiment_id']} | February 2012-September 2026 | 176 matched months | Three draws, 90 networks</p></header>
<div class="facts"><div><strong>{fresh.loc['strong8','cagr_pct']:.2f}%</strong><span>Matched fresh strong-eight CAGR</span></div>
<div><strong>{fresh.loc['s1_positive','cagr_pct']:.2f}%</strong><span>Fresh calibrated-edge CAGR</span></div>
<div><strong>{retained.loc['strong8','cagr_pct']:.2f}%</strong><span>Matched retained strong-eight CAGR</span></div>
<div><strong>{retained.loc['s1_positive','cagr_pct']:.2f}%</strong><span>Retained calibrated-edge CAGR, secondary</span></div></div>
<section><h2>Fresh monthly portfolios</h2><p>Every portfolio is rebuilt monthly using the full eligible country universe. The two controls use the fresh top eight. Adaptive maps can hold a variable number of names. Every parameter choice uses the preceding five years of completed candidate returns and maximizes compounded total return.</p>
{performance(pooled[pooled.arm=='fresh'])}
<p class="subtle">All members are standardized individually before their scores are averaged, including the canonical NN and both retraining controls. CAGR and total return compound actual gross portfolio returns. No IR, turnover or drawdown criterion is used.</p>
{plot(monthly,'fresh')}{plot(monthly,'fresh',True)}</section>
<section><h2>Matched retained baskets</h2><p>Every method uses an eight-name admissible basket, retaining a name until it falls below global rank 16 and filling vacancies from the top ranks. Allocation weights are then calculated within that basket. Sparse weights may give some basket members zero capital. This secondary comparison isolates behavior inside the existing holding framework; it does not test unrestricted breadth.</p>
{performance(pooled[pooled.arm=='retained8'])}
<p class="subtle">Each selected strategy carries its own basket through annual switches. Candidate shadow portfolios provide the past returns used for tuning; their holdings are never substituted into the selected strategy. The direct models trained on fresh allocations, so this retained arm is an execution diagnostic.</p>
{plot(monthly,'retained8')}{plot(monthly,'retained8',True)}</section>
<section><h2>Original controls and normalization</h2>{baseline}<p>The original raw-score portfolios are retained as historical references. Their existing retention paths begin in February2005. Matched retained portfolios initialize in February2007 alongside all corrected candidates, with five years of warmup. They are different, clearly labeled portfolios.</p>
<p>For every corrected model, each network's eligible cross-section is centered and divided by its own standard deviation before averaging. Thus changing an individual member's positive scale or common offset cannot change its influence in the ensemble. Current-month normalization uses scores and eligibility only.</p></section>
<section><h2>What retraining added</h2>{table(pd.DataFrame(paired))}<p>Both columns use the same member normalization, holding convention and past-only family selection. MSE controls select checkpoints using portfolio growth; direct models then fine-tune with the corresponding compound-growth loss. Keeping these controls helps separate checkpoint selection from changing the learning objective.</p>
<p>The completed fits comprise 1,800 MSE trajectories and 21,600 direct fine-tunes. This correction reuses their complete member predictions and reruns aggregation, calibration, construction, tuning and inference. Zero new training phases are claimed. Recovered canonical predictions add 1,980 existing member jobs.</p></section>
<section><h2>Comparison uncertainty</h2><p>None of the nine primary fresh policies has a simultaneous 95% lower CAGR-gap bound above zero against both matched controls.</p>
<p>The retained calibrated-edge family earns {retained.loc['s1_positive','cagr_pct']:.2f}% CAGR versus {retained.loc['strong8','cagr_pct']:.2f}% for its matched strong-eight control. This is a positive secondary point estimate; its interval still includes zero. It is not established superiority.</p>
<details><summary>All 54 declared CAGR comparisons</summary>{intervaltable}</details>
<p class="subtle">10,000 paired circular 12-month block resamples, one simultaneous family across54 comparisons. Eighteen compare fresh policies with matched fresh controls, eighteen compare retained policies with matched retained controls, and eighteen compare fresh policies with the original buffered controls. The intervals condition on observed strategy paths, not the complete research and retraining search.</p></section>
<section><h2>Draw robustness</h2>{''.join(robustness)}<p class="subtle">Each column repeats the full past-only selection. Single draws have30 networks; leave-one-draw-out columns have60. These are descriptive checks, not additional selection objectives.</p></section>
<section><h2>Return by era</h2>{''.join(eratables)}</section>
<section><h2>Interpretation</h2><p class="note">The first experiment's holding-rule confound and member-scale mismatch have been corrected. This comparison evaluates specific declared policies on previously inspected history. Current-vintage, survivor, factor-screening and index-close limitations remain; forward timestamped confirmation has not run. Production is unchanged.</p>
<p>The combined policy now includes both matched controls among its eligible choices. It chooses strictly on past total return and can still underperform them out of sample. The challenger-only selector is reported separately. None is a hindsight choice of the best full-history portfolio.</p>
<p>All settings use the same v6d243 inputs and original annual training origins. Annual calibration/selection never uses that origin's future returns. Positive-edge Stage1 uses a slope-constrained calibration on earlier out-of-sample forecasts; direct positive-part scores are allocation logits. Training is member-wise and does not jointly optimize all90 networks.</p></section>
<section><h2>Evidence</h2><div class="downloads">{''.join(f'<a href="{html.escape(name)}">{html.escape(name)}</a>' for name in links)}</div>
<p class="subtle">Independent numeric audit: {audit['passed']:,} checks passed, reconstructing every member pool, candidate, selection, holding path and bootstrap interval. Hashes and a frozen source snapshot accompany the final archive.</p></section>
</main></body></html>'''
    (out/'report.html').write_text(text)
    for name in ['PREREG.md']:
        (out/name).write_bytes((m.EXP/name).read_bytes())
    for name in ['manifest.json','preflight.json']:
        (out/name).write_bytes((m.WORK/name).read_bytes())
    print(out/'report.html')


if __name__=='__main__':main()
