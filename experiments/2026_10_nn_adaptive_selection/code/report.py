"""Self-contained return-focused research report, generated from audited tables."""
import argparse
import html
import json
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
import common as c

LABELS = {'equal8':'Equal eight', 'strong8':'Strong rank eight', 'combined':'Combined past-only selector',
          's1_overall':'Stage 1 overall selector', 's2_overall':'Stage 2 overall selector'}
for prefix,title in [('s1','Existing'),('s2','Retrained'),('mse','MSE control')]:
    for f in c.FAMILIES:
        LABELS[prefix+'_'+f] = title+' '+{'softmax':'softmax','sparsemax':'sparsemax','entmax':'entmax 1.5','positive':'positive edge'}[f]
COLORS=['#20262d','#005caa','#c44249','#05876b','#ad6a06','#7755a3','#308bba','#b84f8a','#65852f','#dd7849','#6b7780']


def chart(fig, ident):
    fig.update_layout(template='plotly_white', font=dict(family='Arial',size=12),
                      margin=dict(l=55,r=18,t=25,b=115),
                      legend=dict(orientation='h',y=-.18,x=0,font=dict(size=10)),
                      hovermode='x unified', paper_bgcolor='white', plot_bgcolor='white')
    return fig.to_html(full_html=False,include_plotlyjs=False,div_id=ident,
                       config={'responsive':True,'displaylogo':False,'scrollZoom':False})


def table(frame):
    return '<div class="table-scroll">'+frame.to_html(index=False,escape=True,border=0,classes='data')+'</div>'


def main(partial=False):
    out=c.WORK/('stage1_preview' if partial else 'results')
    result=json.loads((out/'summary.json').read_text())
    numeric=json.loads((out/'numeric_validation.json').read_text())
    assert numeric['status']=='passed'
    stats=pd.read_csv(out/'portfolio_summary.csv')
    monthly=pd.read_csv(out/'monthly.csv')
    eras=pd.read_csv(out/'era_returns.csv')
    pooled=stats[stats['case']=='pooled90'].set_index('book')
    primary=['s1_'+f for f in c.FAMILIES] if partial else ['s1_'+f for f in c.FAMILIES]+['s2_'+f for f in c.FAMILIES]+['combined']
    chartbooks=['equal8','strong8']+primary
    wealth=go.Figure()
    for i,k in enumerate(chartbooks):
        rows=monthly[(monthly['case']=='pooled90')&(monthly.book==k)]
        wealth.add_trace(go.Scatter(x=rows.date,y=np.cumprod(1+rows.returns),name=LABELS[k],
                                   line=dict(color=COLORS[i],width=3 if k in ['equal8','strong8','combined'] else 1.5)))
    wealth.update_layout(height=520,yaxis_title='Growth of $1',xaxis_title=None)
    growthchart=chart(wealth,'wealth-chart')
    spread=go.Figure()
    for i,k in enumerate(primary):
        rows=monthly[(monthly['case']=='pooled90')&(monthly.book==k)]
        control=monthly[(monthly['case']=='pooled90')&(monthly.book=='strong8')]
        spread.add_trace(go.Scatter(x=rows.date,y=np.cumprod(1+rows.returns.to_numpy())/np.cumprod(1+control.returns.to_numpy()),
                                   name=LABELS[k],line=dict(color=COLORS[i+2],width=2)))
    spread.add_hline(y=1,line_dash='dot',line_color='#20262d')
    spread.update_layout(height=480,yaxis_title='Wealth relative to strong rank eight')
    relativechart=chart(spread,'relative-chart')
    ordered=pooled.sort_values('cagr_pct',ascending=False)
    display=pd.DataFrame({'Portfolio':[LABELS[k] for k in ordered.index],
                          'Role':['Control' if k in ['equal8','strong8'] else 'Primary' if k in primary else 'Secondary' for k in ordered.index],
                          'CAGR':[f'{v:.2f}%' for v in ordered.cagr_pct],
                          'Total return':[f'{v:,.1f}%' for v in ordered.total_return_pct],
                          '$1 becomes':[f'${v:.3f}' for v in ordered.ending_wealth],
                          'vs Equal 8':[f'{v:+.2f} pp' for v in ordered.gap_vs_equal8_pp],
                          'vs Strong 8':[f'{v:+.2f} pp' for v in ordered.gap_vs_strong8_pp],
                          'Mean holdings':[f'{v:.1f}' for v in ordered.mean_held],
                          'Effective holdings':[f'{v:.1f}' for v in ordered.mean_effective_held]})
    robust=stats.pivot(index='book',columns='case',values='cagr_pct').reindex(pooled.index)
    robust=robust.map(lambda v:f'{v:.2f}%')
    robust.index=robust.index.map(LABELS); robust=robust.reset_index().rename(columns={'book':'Portfolio'})
    era=eras[(eras['case']=='pooled90')&(eras.period.isin(['first88','last88','2020plus']))]
    era=era.pivot(index='book',columns='period',values='cagr_pct').reindex(pooled.index)
    era=era.map(lambda v:f'{v:.2f}%'); era.index=era.index.map(LABELS)
    era=era.reset_index().rename(columns={'book':'Portfolio','first88':'First 88 months','last88':'Last 88 months','2020plus':'2020 onward'})
    if partial:
        headline='Allocation alone trails both eight-name controls'
        status='STAGE 1 COMPLETE; RETRAINING IN PROGRESS'
        inference='<p>No full-study verdict yet. The combined selector and direct retraining comparisons are not available in this preview.</p>'
    else:
        passed=result['inference']['historical_gate_pass']
        headline='Historical improvement requires forward confirmation' if passed else 'No challenger clears the registered improvement gate'
        status='HISTORICAL WATCH; NOT PRODUCTION APPROVED' if passed else 'NO ESTABLISHED IMPROVEMENT; PRODUCTION UNCHANGED'
        contrast=pd.read_csv(out/'contrasts.csv')
        inference=table(pd.DataFrame({'Portfolio':contrast.book.map(LABELS),'Control':contrast.control.map(LABELS),
                                      'CAGR gap':[f'{v:+.2f} pp' for v in contrast.cagr_gap_pp],
                                      'Ordinary 95% interval':[f'[{a:+.2f}, {b:+.2f}]' for a,b in zip(contrast.ordinary_low,contrast.ordinary_high)],
                                      'Simultaneous 95% interval':[f'[{a:+.2f}, {b:+.2f}]' for a,b in zip(contrast.simultaneous_low,contrast.simultaneous_high)]}))
    intro=('The four allocation families use the same existing forecasts, with their parameters selected from the preceding five years. '
           'Retraining changes the learning objective, keeping inputs, architecture and annual fit cadence fixed. '
           'Every outer choice maximizes past compounded total return. No IR, turnover or drawdown penalty is used.')
    retrain=('Pending: 1,800 MSE trajectories and 21,600 direct fine-tunes.' if partial else
             'Complete: 1,800 MSE trajectories and 21,600 direct fine-tunes; all 90-member ensembles present. '
             'Each MSE trajectory also supplies 12 growth-stopped checkpoint controls. Those controls distinguish checkpoint selection from direct-loss fine-tuning.')
    links=['portfolio_summary.csv','monthly.csv','candidate_monthly.csv','choices.json','era_returns.csv','numeric_validation.json','summary.json','weights.npz']
    if not partial: links+=['contrasts.csv','training_accounting.csv','mean_scores.npz']
    body=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Adaptive NN allocation and retraining</title><style>
*{{box-sizing:border-box}}body{{margin:0;color:#20262d;background:#fff;font:15px/1.55 Arial,sans-serif;letter-spacing:0}}
main{{max-width:1260px;margin:auto;padding:28px 28px 70px}}header{{border-bottom:3px solid #087d68;padding-bottom:22px}}
h1{{font-size:30px;line-height:1.15;margin:8px 0 14px}}h2{{font-size:22px;margin:32px 0 12px}}h3{{font-size:17px}}
p{{max-width:1050px}}.status{{color:#006952;font-size:12px;font-weight:bold}}.subtle{{color:#5a626c}}
.facts{{display:flex;flex-wrap:wrap;gap:22px;border-bottom:1px solid #cbd2d8;padding:18px 0}}.facts strong{{display:block;font-size:23px}}
.facts span{{font-size:12px}}section{{border-bottom:1px solid #dce1e5;padding-bottom:24px}}a{{color:#005caa}}
.table-scroll{{max-width:100%;overflow-x:auto;margin:12px 0}}table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{text-align:right;padding:10px 12px;border-bottom:1px solid #e0e5e8;white-space:nowrap}}th{{background:#eef3f5;color:#374550}}
th:first-child,td:first-child{{text-align:left}}tbody tr:nth-child(even){{background:#fafcfc}}.js-plotly-plot{{width:100%;min-width:0}}
.downloads{{display:flex;flex-wrap:wrap;gap:12px 20px}}.warning{{border-left:3px solid #a54a31;padding-left:15px}}
@media(max-width:640px){{main{{padding:18px 12px 40px}}h1{{font-size:25px}}h2{{font-size:20px}}.facts{{gap:16px}}.facts strong{{font-size:21px}}th,td{{padding:9px}}}}
</style><script>{get_plotlyjs()}</script></head><body><main>
<header><div class="status">{status}</div><h1>Adaptive NN allocation and retraining</h1><h3>{headline}</h3>
<p class="subtle">{result['experiment_id']} | February 2012-September 2026 | 176 matched months | 34-country input universe, date-eligible membership</p></header>
<div class="facts"><div><strong>{pooled.loc['equal8','cagr_pct']:.2f}%</strong><span>Equal eight CAGR</span></div>
<div><strong>{pooled.loc['strong8','cagr_pct']:.2f}%</strong><span>Strong rank eight CAGR</span></div>
<div><strong>{'Pending' if partial else format(pooled.loc['combined','cagr_pct'],'.2f')+'%'}</strong><span>Combined past-only selector CAGR</span></div>
<div><strong>{numeric['passed']:,}</strong><span>Numerical audit checks passed</span></div></div>
<section><h2>Matched results</h2><p>{intro}</p>{table(display)}
<p class="subtle">CAGR is annualized compounded gross return. Total return and ending wealth use exactly the same 176 months. Holdings describe concentration; they do not select or reject a strategy.</p></section>
<section><h2>Portfolio wealth</h2>{growthchart}{relativechart}</section>
<section><h2>Training comparison</h2><p>{retrain}</p>
<p>Stage 1 tests softmax, sparsemax, entmax 1.5 and calibrated positive-edge weights across 42 settings. Stage 2 tests 12 direct allocation objectives and 12 matched MSE controls. Softmax remains dense; sparse maps choose a variable support. Direct positive-edge outputs are allocation logits, not calibrated return forecasts. Each member trains against its own allocation; 90 raw scores are averaged before final allocation. This is not joint end-to-end optimization of the entire ensemble.</p>
<p>Both eight-name controls retain an existing holding while it remains in the top 16. Equal eight assigns 12.5% each. Strong rank eight assigns weights 8 through 1 divided by 36 within the held basket. New allocation maps are stateless; this experiment changes both selection and holding persistence, so it does not isolate removal of fixed K from removal of hysteresis.</p></section>
<section><h2>Matched inference</h2>{inference}<p class="subtle">10,000 paired circular 12-month block resamples. The simultaneous intervals cover all 18 registered primary CAGR comparisons. A historical pass requires an interval above zero against both controls. These intervals condition on realized strategy paths: they do not bootstrap the full retraining/search procedure and are not proof of future alpha.</p></section>
<section><h2>Training-draw robustness</h2>{table(robust)}<p class="subtle">Each column repeats allocation and parameter selection for that ensemble. Raw scores are averaged before weighting. Individual draws contain 30 networks; leave-one-draw-out ensembles contain 60.</p></section>
<section><h2>Return by era</h2>{table(era)}</section>
<section><h2>Limits and decision</h2><p class="warning">This is chronological historical research, not an untouched holdout or forward test. The history and factor set were previously inspected; current-vintage, survivor, screening and index-close limitations remain. Past-only tuning prevents direct use of future outcomes within this study, but cannot undo earlier research selection. Production remains unchanged.</p>
<p>Annual training uses the preceding 60 months, split into 53 training and 7 validation months. Annual outer selection uses the preceding 60 genuine out-of-sample candidate returns. Training and calibration never receive the prediction month's outcome. No fixed top-eight count is imposed on challengers, but temperatures and thresholds remain tunable parameters.</p></section>
<section><h2>Reproducible evidence</h2><div class="downloads">{''.join(f'<a href="{x}">{html.escape(x)}</a>' for x in links)}</div>
<p class="subtle">Source specification: PREREG.md in the experiment folder. Input and training-source hashes are frozen in the run manifest. This page is {'a partial stage-one preview' if partial else 'the full study report, subject to final browser and archival validation'}.</p></section>
</main></body></html>'''
    (out/'report.html').write_text(body)
    print(out/'report.html')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--stage1',action='store_true')
    main(parser.parse_args().stage1)
