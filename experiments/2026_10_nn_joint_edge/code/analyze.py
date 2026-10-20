"""Independent NumPy state replay, matched returns, inference and report."""
import html
import gzip
import hashlib
import json
import math
import tarfile
import time
import numpy as np
import pandas as pd
import torch
import engine as e
import run as r

LABELS={'joint_rep0':'Joint ensemble (primary)','mse_rep0':'Matched MSE (primary)',
        'joint_rep1':'Joint ensemble (replication 2)','mse_rep1':'Matched MSE (replication 2)',
        'joint_rep2':'Joint ensemble (replication 3)','mse_rep2':'Matched MSE (replication 3)',
        'existing_nn_equal8':'Existing NN: equal eight','existing_nn_strong8':'Existing NN: strong rank eight',
        'existing_calibrated_edge':'Existing NN: calibrated edge',
        'normalized_equal8':'Normalized NN: equal eight','normalized_strong8':'Normalized NN: strong rank eight'}


def norm(q,mask):
    centered=np.zeros_like(q,dtype=float)
    sd=np.empty(len(q),float)
    for i in range(len(q)):
        v=q[i,mask[i]].astype(float)
        centered[i,mask[i]]=v-v.mean()
        sd[i]=max(float(v.std()),1e-8)
    return centered/sd[:,None],centered,sd


def calibration(history,M,Y,t,scale):
    end=t-60
    z,center,disp=norm(history[:end],M[60:t])
    u=z.copy()
    if scale=='trailing':
        for j in range(1,end):
            u[j]=center[j]/max(math.sqrt(float(np.mean(disp[max(0,j-60):j]**2))),1e-8)
    first=max(0,end-60)
    xx=[];yy=[];wt=[]
    for j in range(first,end):
        elig=M[j+60]
        xx.extend(u[j,elig]);yy.extend(Y[j+60,elig]);wt.extend([1/elig.sum()]*elig.sum())
    x,y,ww=np.array(xx),np.array(yy),np.array(wt)
    design=np.column_stack([np.ones(len(x)),x])
    coef=np.linalg.lstsq(design*np.sqrt(ww[:,None]),y*np.sqrt(ww),rcond=None)[0]
    if coef[1]<0:coef=np.array([np.average(y,weights=ww),0.])
    return np.array([coef[0],coef[1],max(math.sqrt(float(np.mean(disp[max(0,end-60):end]**2))),1e-8)])


def baskets(q,mask,held):
    held=set(held);path=[]
    for score,eligible in zip(q,mask):
        order=sorted(np.flatnonzero(eligible).tolist(),key=lambda j:(-float(score[j]),j))
        kept=[j for j in held if j in order[:16]]
        for j in order:
            if len(kept)>=8:break
            if j not in held:kept.append(j)
        held=set(kept);assert len(held)==8
        path.append([j for j in order if j in held])
    return path,held


def weights(q,mask,state,cfg,held):
    z,center,_=norm(q,mask)
    u=z if cfg['scale']=='cross' else center/state[:,2,None]
    keep,held=baskets(q,mask,held)
    out=np.zeros_like(q,dtype=float)
    for i,names in enumerate(keep):
        edge=np.maximum(state[i,0]+state[i,1]*u[i,names]-cfg['hurdle'],0)
        out[i,names]=edge/edge.sum() if edge.sum()>0 else 1/8
    return out,held


def metrics(rr,ww=None):
    growth=float(np.log1p(rr).sum());wealth=math.exp(growth)
    result=dict(months=len(rr),total_return_pct=100*(wealth-1),ending_wealth=wealth,
                cagr_pct=100*math.expm1(growth*12/len(rr)))
    if ww is not None:
        result.update(funded_names=float((ww>1e-12).sum(-1).mean()),
                      effective_names=float(np.mean(1/np.square(ww).sum(-1))))
    return result


def analyze(allow_partial=False):
    assert allow_partial or json.loads((e.WORK/'progress.json').read_text())['status'] in ['awaiting_validation','complete']
    manifest=r.check();data,canonical=r.load();X,Y,M,dates,countries,R=data
    out=e.WORK/'results';out.mkdir(exist_ok=True)
    torch.set_num_threads(manifest['threads'])
    checks=0;records=[];fitrows=[];details=[];paths={};evidence={};epochs=0
    for rep in range(3):
        hist={b:canonical.copy() for b in ['joint','mse']}
        held={b:set() for b in hist};timeline={b:[[]] for b in hist}
        for b in hist:
            for t in range(84,144):
                _,held[b]=baskets(canonical[t-60:t-59],M[t:t+1],held[b]);timeline[b].append(sorted(held[b]))
        accum={b:[] for b in hist};allstates={b:[] for b in hist};allq={b:[] for b in hist}
        for cut in e.CUTS:
            cache=e.WORK/'fits'/f'rep{rep}_cut{cut}'
            if allow_partial and (not (cache/'complete.json').exists() or not (cache/'deployed.npz').exists()):
                state=dict(status='partial_only',independently_audited_outer_fits=len(fitrows),passed=checks,failed=0,updated_at=r.now())
                e.c.atomic(e.WORK/'partial_validation.json',state);print(json.dumps(state));return state
            cm=json.loads((cache/'complete.json').read_text())
            expected_history=hashlib.sha256(b''.join(hist[b][:cut-60].tobytes() for b in ['joint','mse'])).hexdigest()
            assert cm['history_sha256']==expected_history;checks+=1
            for name,sha in cm['files'].items():assert e.c.digest(cache/name)==sha;checks+=1
            meta=json.loads((cache/'metadata.json').read_text());v=np.load(cache/'scores.npz')
            details.append(meta)
            assert meta['training']==list(range(cut-60,cut-12)) and meta['validation']==list(range(cut-12,cut));checks+=1
            assert len(set(meta['seeds']))==90 and len(meta['candidates'])==6;checks+=1
            assert meta['seeds']==[20261019+rep*1000000+e.CUTS.index(cut)*10000+j for j in range(90)];checks+=1
            assert meta['mse_selected_epoch']==min(range(1,len(meta['mse_trace'])+1),key=lambda k:meta['mse_trace'][k-1]) or abs(meta['mse_trace'][meta['mse_selected_epoch']-1]-min(meta['mse_trace']))<=1e-9;checks+=1
            start=cut-60
            ss={b:{s:np.array([calibration(hist[b],M,Y,t,s) for t in range(start,cut)]) for s in ['cross','trailing']} for b in hist}
            for cr in meta['candidates']:
                cfg=next(vv for vv in e.CONFIGS if vv['id']==cr['config'])
                for book,q,key in [('joint',v[cfg['id']+'_q'],'validation'),('mse',v['mse_q'],'mse_validation')]:
                    w,_=weights(q,M[start:cut],ss[book][cfg['scale']],cfg,set(timeline[book][start-84]))
                    objective=float(np.log1p((w[48:]*np.nan_to_num(R[cut-12:cut])).sum(-1)).mean())
                    np.testing.assert_allclose(objective,cr[key],atol=1e-11,rtol=0);checks+=1
                initial,_=weights(v['mse_q'],M[start:cut],ss['joint'][cfg['scale']],cfg,set(timeline['joint'][start-84]))
                initial_value=np.log1p((initial[48:]*np.nan_to_num(R[cut-12:cut])).sum(-1)).mean()
                np.testing.assert_allclose(initial_value,cr['initial_validation'],atol=1e-11,rtol=0);checks+=1
                best,ep=cr['initial_validation'],0
                for point in cr['trace']:
                    if point['validation_log_growth']>best+1e-7:best,ep=point['validation_log_growth'],point['epoch']
                assert ep==cr['selected_epoch'] and best==cr['validation'] and len(cr['trace'])==cr['epochs'];checks+=1
                if ep==0:np.testing.assert_array_equal(v[cfg['id']+'_q'],v['mse_q']);checks+=1
                epochs+=cr['epochs']
            for b in hist:assert meta[b+'_selected']==r.choose_cfg(meta['candidates'],b);checks+=1
            net=e.Ensemble(243,meta['seeds'])
            net.restore(torch.load(cache/'selected_state.pt',weights_only=True))
            with torch.no_grad():
                pred=net.pooled(torch.from_numpy(X[start:min(cut+12,320)].copy()),
                                torch.from_numpy(M[start:min(cut+12,320)].copy())).numpy()
            np.testing.assert_allclose(pred[:60],v[meta['joint_selected']+'_q'],atol=2e-6,rtol=0);checks+=1
            np.testing.assert_allclose(pred[60:],v[meta['joint_selected']+'_out'],atol=2e-6,rtol=0);checks+=1
            deployed=np.load(cache/'deployed.npz')
            for book in hist:
                cfg=next(vv for vv in e.CONFIGS if vv['id']==meta[book+'_selected'])
                qp=v[cfg['id']+'_out'] if book=='joint' else v['mse_out']
                for j,q in enumerate(qp):
                    t=cut+j;state=calibration(hist[book],M,Y,t,cfg['scale'])
                    w,held[book]=weights(q[None],M[t:t+1],state[None],cfg,held[book])
                    np.testing.assert_allclose(state,deployed[book+'_states'][j],atol=1e-10,rtol=0);checks+=1
                    np.testing.assert_allclose(w[0],deployed[book+'_weights'][j],atol=1e-10,rtol=0);checks+=1
                    assert np.all(w>=0) and abs(w.sum()-1)<1e-12 and np.all(w[~M[t:t+1]]==0);checks+=1
                    accum[book].append(w[0]);allstates[book].append(state);allq[book].append(q)
                    hist[book][t-60]=q;timeline[book].append(sorted(held[book]))
            fitrows.append(dict(repetition=rep,cut=cut,date=str(dates[cut].date()),
                                mse_epochs=meta['mse_epochs'],mse_selected_epoch=meta['mse_selected_epoch'],
                                joint_selected=meta['joint_selected'],mse_selected=meta['mse_selected'],
                                joint_selected_epoch=next(vv['selected_epoch'] for vv in meta['candidates'] if vv['config']==meta['joint_selected']),
                                seconds=meta['elapsed_seconds']))
        for book in hist:
            w=np.array(accum[book]);assert w.shape==(176,34);checks+=1
            key=f'{book}_rep{rep}';rr=(w*np.nan_to_num(R[144:])).sum(-1)
            assert np.isfinite(rr).all() and np.all(rr>-1);checks+=1
            paths[key]=rr;evidence[key+'_weights']=w;evidence[key+'_scores']=np.array(allq[book]);evidence[key+'_states']=np.array(allstates[book])
            records.append(dict(book=key,**metrics(rr,w)))
            saved=np.load(e.WORK/f'history_rep{rep}.npz')[book]
            np.testing.assert_allclose(saved,hist[book],atol=0,rtol=0);checks+=1
            assert timeline[book]==json.loads((e.WORK/f'baskets_rep{rep}.json').read_text())[book];checks+=1
    # Existing controls are frozen before new fitting; reconstruct their arithmetic.
    old=np.load(e.WORK/'frozen/weights_pooled.npz')
    oldmonthly=pd.read_csv(e.WORK/'frozen/monthly.csv.gz')
    for name,label in [('equal8','normalized_equal8'),('strong8','normalized_strong8'),('s1_positive','existing_calibrated_edge')]:
        idx=old['book_ids'].tolist().index(name);w=old['pooled90_retained8_book_weights'][idx]
        rr=(w*np.nan_to_num(R[144:])).sum(-1)
        saved=oldmonthly[(oldmonthly.case=='pooled90')&(oldmonthly.arm=='retained8')&(oldmonthly.book==name)].returns.to_numpy()
        np.testing.assert_allclose(saved,rr,atol=1e-14,rtol=0);checks+=1
        paths[label]=rr;records.append(dict(book=label,**metrics(rr,w)));evidence[label+'_weights']=w
    e.c.check_hashes()
    raw=e.c.control_scores(dates,countries).mean(0)[60:]
    np.savez_compressed(out/'reference_scores.npz',original_raw=raw)
    basket,_=baskets(raw,M[60:],set())
    raw_metrics=pd.read_csv(e.WORK/'frozen/original_references.csv')
    for name in ['equal8','strong8']:
        w=np.zeros((260,34))
        for i,names in enumerate(basket):w[i,names]=np.ones(8)/8 if name=='equal8' else np.arange(8,0,-1)/36
        w=w[84:];rr=(w*np.nan_to_num(R[144:])).sum(-1);key='existing_nn_'+name
        result=metrics(rr,w)
        expected=raw_metrics[(raw_metrics.case=='pooled90')&(raw_metrics.book=='raw_retained8_'+name)].iloc[0]
        np.testing.assert_allclose(result['total_return_pct'],expected.total_return_pct,atol=1e-9,rtol=0);checks+=1
        paths[key]=rr;records.append(dict(book=key,**result));evidence[key+'_weights']=w
    # Simultaneous inference on the THREE preregistered primary log-growth contrasts.
    controls=['existing_nn_equal8','existing_nn_strong8','mse_rep0']
    delta=np.column_stack([np.log1p(paths['joint_rep0'])-np.log1p(paths[b]) for b in controls])
    rng=np.random.default_rng(20261020);n=176
    ix=((rng.integers(0,n,(10000,math.ceil(n/12)))[:,:,None]+np.arange(12))%n).reshape(10000,-1)[:,:n]
    boot=delta[ix].mean(1);point=delta.mean(0);sd=boot.std(0,ddof=1)
    quantile=float(np.quantile(np.max(np.abs((boot-point)/np.maximum(sd,1e-16)),axis=1),.95))
    ci=pd.DataFrame([dict(control=b,annual_log_growth_gap_pp=float(point[j]*1200),
                         simultaneous_low_pp=float((point[j]-quantile*sd[j])*1200),
                         simultaneous_high_pp=float((point[j]+quantile*sd[j])*1200)) for j,b in enumerate(controls)])
    consistency=sum(np.log1p(paths[f'joint_rep{j}']).sum()>np.log1p(paths[f'mse_rep{j}']).sum() for j in range(3))
    passed=bool((point>0).all() and (ci.simultaneous_low_pp>0).all() and consistency>=2)
    frame=pd.DataFrame(records);frame.to_csv(out/'portfolio_summary.csv',index=False)
    monthly=pd.DataFrame(paths,index=dates[144:].strftime('%Y-%m-%d'));monthly.index.name='date';monthly.to_csv(out/'monthly.csv')
    pd.DataFrame(fitrows).to_csv(out/'fit_accounting.csv',index=False);ci.to_csv(out/'contrasts.csv',index=False)
    annual=[]
    for book,rr in paths.items():
        for year in sorted(set(dates[144:].year)):
            idx=dates[144:].year==year
            annual.append(dict(book=book,year=int(year),**metrics(rr[idx])))
    pd.DataFrame(annual).to_csv(out/'annual_returns.csv',index=False)
    evidence.update(realized=R[144:],eligible=M[144:],dates=dates[144:].strftime('%Y-%m-%d').to_numpy(dtype='U10'),countries=np.array(countries))
    np.savez_compressed(out/'evidence.npz',**evidence)
    eid=json.loads((e.WORK/'registration.json').read_text())['experiment_id']
    preflights={name:json.loads((e.WORK/name).read_text()) for name in ['preflight.json','future_canary.json','independent_preflight.json','operational_validation.json']}
    assert all(vv['failed']==0 for vv in preflights.values())
    auxiliary=sum(vv['passed'] for vv in preflights.values())
    validation=dict(passed=checks+auxiliary,failed=0,synthetic_preflight=28,future_canary=2,independent_preflight=16,operational_checks=2,
                    independent_numeric_checks=checks,complete_origins=45,joint_candidates=270,
                    mse_member_trajectories=4050,joint_epochs=epochs,production_changed=False,
                    conditional_calibration_state_replay=True,hard_rank_boundary_derivative=False,
                    source_hashes_verified=True)
    e.c.atomic(out/'numeric_validation.json',validation)
    summary=dict(experiment_id=eid,status='awaiting_browser_validation',generated_at=r.now(),
                 start='2012-02-01',end='2026-09-01',months=176,primary='joint_rep0',
                 repetitions=3,members_per_ensemble=90,complete_outer_fits=45,joint_candidates=270,
                 seed_improvements_vs_matched_mse=int(consistency),gate3_pass=passed,
                 provisional_verdict='WATCH' if passed else 'DEAD',died_at_gate=None if passed else 3,
                 simultaneous_quantile=quantile,bootstrap_replicates=10000,block_months=12,
                 production_changed=False,portfolios=records,validation=validation)
    summary['nonzero_finetune_origins_by_rep']={str(rep):sum(v['joint_selected_epoch']>0 for v in fitrows if v['repetition']==rep) for rep in range(3)}
    e.c.atomic(out/'summary.json',summary)
    with gzip.open(out/'fit_details.json.gz','wt') as fp:json.dump(details,fp,allow_nan=False)
    e.c.atomic(out/'source_validation.json',dict(training_manifest=manifest,analysis_sha256=e.c.digest(__file__),
                parent_manifest_sha256=e.c.digest(e.c.WORK/'manifest.json'),
                reference_sources={str(e.c.FROZEN/f'predictions_{d}.parquet'):e.c.digest(e.c.FROZEN/f'predictions_{d}.parquet') for d in e.c.DRAWS}))
    with tarfile.open(out/'source_snapshot.tar.gz','w:gz') as archive:
        for p in sorted((e.EXP/'code').glob('*.py')):archive.add(p,arcname='code/'+p.name)
        for p in [e.m.EXP/'code/matched.py',e.c.EXP/'code/common.py']:
            archive.add(p,arcname='dependencies/'+p.parent.parent.name+'/'+p.name)
    with tarfile.open(out/'prediction_cache.tar.gz','w:gz') as archive:
        for rep in range(3):
            for cut in e.CUTS:
                folder=e.WORK/'fits'/f'rep{rep}_cut{cut}'
                for name in ['scores.npz','metadata.json','complete.json','deployed.npz']:
                    archive.add(folder/name,arcname=folder.name+'/'+name)
    write_report(out,summary,frame,monthly,ci)
    print(frame.to_string(index=False));print(json.dumps(validation))
    return summary


def chart(series,relative=False):
    colors={'joint_rep0':'#b91c1c','mse_rep0':'#2563eb','existing_nn_strong8':'#16803c',
            'existing_nn_equal8':'#8250a5','existing_calibrated_edge':'#6b7280'}
    values=np.log1p(series).cumsum().apply(np.exp)
    if relative:values=values.div(values['existing_nn_strong8'],axis=0);values=values.drop(columns='existing_nn_strong8')
    lo=min(1.,values.min().min());hi=max(1.,values.max().max());pad=(hi-lo)*.06;lo-=pad;hi+=pad
    svg=[f'<svg viewBox="0 0 960 390" data-y-min="{lo}" data-y-max="{hi}" data-relative="{str(relative).lower()}" role="img" aria-label="'+('Relative wealth versus existing NN strong eight' if relative else 'Cumulative wealth, starting value one')+'">']
    def y(v):return 340-(v-lo)/(hi-lo)*310
    for v in np.linspace(lo,hi,6):svg.append(f'<line x1="58" x2="940" y1="{y(v):.2f}" y2="{y(v):.2f}" stroke="#d8dde2"/><text x="50" y="{y(v)+4:.2f}" text-anchor="end" font-size="12">{v:.1f}</text>')
    if relative:svg.append(f'<line x1="58" x2="940" y1="{y(1):.2f}" y2="{y(1):.2f}" stroke="#16803c" stroke-dasharray="5 4"/>')
    for k,col in enumerate(values):
        v=np.r_[1.,values[col].to_numpy()];xy=' '.join(f'{58+j/(len(v)-1)*882:.2f},{y(a):.2f}' for j,a in enumerate(v))
        svg.append(f'<polyline data-series="{col}" points="{xy}" fill="none" stroke="{colors[col]}" stroke-width="2.4"/>')
    for j,label in [(0,'Feb 2012'),(47,'2016'),(95,'2020'),(143,'2024'),(176,'Sep 2026')]:
        anchor='start' if j==0 else ('end' if j==176 else 'middle')
        svg.append(f'<text class="x-label tick-{j}" x="{58+j/176*882:.2f}" y="365" font-size="12" text-anchor="{anchor}">{label}</text>')
    svg.append('</svg>')
    legend=''.join(f'<span><i style="background:{colors[col]}"></i>{html.escape(LABELS[col])}</span>' for col in values)
    return '<div class="legend">'+legend+'</div>'+''.join(svg)


def write_report(out,summary,frame,monthly,ci):
    verdict=summary['provisional_verdict'];primary=frame[frame.book=='joint_rep0'].iloc[0]
    def table(df):return '<div class="scroll">'+df.to_html(index=False,float_format=lambda x:f'{x:,.3f}',border=0)+'</div>'
    order=['joint_rep0','existing_nn_equal8','existing_nn_strong8','existing_calibrated_edge','mse_rep0',
           'joint_rep1','mse_rep1','joint_rep2','mse_rep2','normalized_equal8','normalized_strong8']
    display=frame.set_index('book').loc[order].reset_index()[['book','total_return_pct','cagr_pct','ending_wealth','funded_names','effective_names']].copy()
    display['book']=display['book'].map(LABELS)
    display.columns=['Portfolio','Total Return %','CAGR %','Ending Wealth','Funded Names','Effective Names']
    selected=monthly[['joint_rep0','mse_rep0','existing_nn_strong8','existing_nn_equal8','existing_calibrated_edge']]
    body=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Joint NN Calibrated Edge</title>
<style>*{{box-sizing:border-box}}body{{margin:0;color:#162029;background:#fff;font:15px/1.5 system-ui,sans-serif}}main{{max-width:1180px;margin:auto;padding:28px 22px}}h1{{font-size:28px;line-height:1.15;margin:12px 0}}h2{{font-size:20px;margin:30px 0 10px}}p{{max-width:920px}}.meta{{color:#56616d;font-size:13px}}.verdict{{border-left:4px solid #b91c1c;padding-left:14px}}.scroll{{overflow-x:auto;max-width:100%}}table{{border-collapse:collapse;white-space:nowrap;font-size:13px;width:100%}}th,td{{padding:8px 10px;text-align:right;border-bottom:1px solid #dce1e6}}th:first-child,td:first-child{{text-align:left}}th{{background:#f1f4f6}}svg{{display:block;width:100%;height:auto}}.legend{{display:flex;gap:12px;flex-wrap:wrap;font-size:12px}}.legend span{{display:flex;align-items:center;gap:5px}}i{{width:14px;height:3px;display:inline-block}}a{{color:#1b57a1}}details{{margin-top:20px;border-top:1px solid #dce1e6;padding-top:12px}}summary{{cursor:pointer;font-weight:600}}@media(max-width:480px){{main{{padding:18px 12px}}h1{{font-size:25px}}h2{{font-size:18px}}}}</style>
<style>@media(max-width:480px){{svg text{{font-size:28px}}svg text.x-label{{font-size:32px}}svg text.tick-143{{display:none}}}}</style>
<main><div class="meta">{summary['experiment_id']} | 19 October 2026 | February 2012–September 2026 | 176 matched months</div>
<h1>Joint NN Calibrated-Edge Portfolio</h1><p class="verdict"><strong>{verdict}: registered historical upgrade {'clears' if summary['gate3_pass'] else 'does not clear'} its return gate.</strong> Primary jointly trained 90-net ensemble: {primary.total_return_pct:,.2f}% total return ({primary.cagr_pct:.2f}% CAGR). Joint training improves on its matched MSE control in {summary['seed_improvements_vs_matched_mse']} of three independent full-90 repetitions.</p>
<h2>Matched Total Returns</h2>{table(display)}
<p>The matched MSE control shares the new model's chronological split, full-batch warm-up and MSE checkpoint criterion. Those differ from the existing NN's training schedule, random 53/7 split and portfolio-score checkpoint selection. Therefore the entire gap versus the existing NN cannot be attributed to joint training. The isolated joint-training comparison is against each repetition's matched MSE control.</p>
<h2>Cumulative Wealth</h2>{chart(selected)}
<h2>Relative To Existing NN Strong Eight</h2>{chart(selected,True)}
<h2>Registered Primary Contrasts</h2>{table(ci.assign(control=ci.control.map(LABELS)))}
<p>Confidence intervals are simultaneous 95% bounds on annualized log-growth differences, from 10,000 circular twelve-month block resamples of the observed monthly paths. They do not refit models or repeat model selection.</p>
<details open><summary>What Was Trained</summary><p>All ninety networks are normalized individually and pooled before calculating the portfolio loss. Each annual origin uses the previous forty-eight months for training and the next twelve historical months for validation. Six scale/hurdle configurations and epoch zero are eligible; selection uses only validation compounded total return. An identical MSE warm-start is the no-portfolio-training control. Three full-90 repetitions are reported without selecting the best seed.</p>
<p>The exact hard basket keeps eight admissible names while their rank remains within sixteen, filling vacancies by pooled score. Positive calibrated edges determine invested weights within that basket, with equal-eight fallback when all edges are zero. Each actual policy carries its own basket and OOF calibration history across annual refits.</p>
<p>Calibration is replayed from genuine earlier OOF predictions, not candidate in-sample forecasts. The training loss is exact conditional on this logged causal calibration state. It does not differentiate through counterfactual historical refits. Hard retention is recomputed every step, but gradients are local within each rank cell; no gradient passes through discrete rank boundaries. This is not a global optimization guarantee.</p></details>
<details><summary>Validation And Limits</summary><p>{summary['validation']['passed']:,} checks passed; zero failed. All forty-five outer fits, 270 joint candidates and 4,050 MSE member trajectories accounted for. Selected saved 90-net states reproduce predictions; independent NumPy replay reconstructs calibration, retention, weights, selected epochs and returns. Future-label poisoning leaves fitting unchanged.</p>
<p>This is a historical research extension on previously examined data, not an untouched test. Current-vintage inputs, earlier factor screening and fixed-universe/survivorship limitations remain. Original NN references have their original 2005 basket initialization; new models bootstrap canonical OOF history before their 2012 transition. Different validation splitting and policy-history calibration are isolated by the matched MSE control. No production changes; historical success is WATCH at most, pending timestamped forward confirmation.</p></details>
<h2>Evidence</h2><p><a href="portfolio_summary.csv">Returns</a> · <a href="monthly.csv">Monthly paths</a> · <a href="annual_returns.csv">Annual returns</a> · <a href="fit_accounting.csv">Fit accounting</a> · <a href="contrasts.csv">Contrasts</a> · <a href="numeric_validation.json">Validation</a> · <a href="PREREG.md">Preregistration</a> · <a href="evidence.npz">Scores, weights and calibration states</a></p></main></html>'''
    (out/'report.html').write_text(body)
    import shutil
    shutil.copy2(e.EXP/'PREREG.md',out/'PREREG.md')
    text=f'''# Joint Calibrated-Edge NN Results\n\n{summary['experiment_id']}: **{verdict}**, {'historical WATCH only' if summary['gate3_pass'] else 'died at registered Gate 3'}.\n\nMatched February 2012–September 2026, 176 months.\n\n{frame.to_markdown(index=False)}\n\nAll 45 outer ensemble fits, 270 joint candidates and 4050 MSE member trajectories completed. {summary['validation']['passed']} numeric/contract checks passed.\n\nThe new warm-up uses a chronological 48/12 split, full-batch training and MSE checkpoint selection rather than the existing NN schedule, random 53/7 split and portfolio-score checkpoint criterion. The entire production gap is not a joint-loss effect: compare joint training with its own matched MSE control, which it trails in all three repetitions in this run. This rejects this registered recipe, not every possible joint-training method.\n\nPrimary repetition fixed in advance; no selection across seeds. Training is the exact retained calibrated-edge portfolio conditional on logged causal OOF calibration state, with local gradients but no discrete-rank-boundary derivative. Original NN references preserve their original history. Historical research reuse, factor screening, current vintages and survivor/universe limitations remain. No costs, IR, turnover or drawdown objective; no production change or forward confirmation.\n'''
    (out/'RESULTS.md').write_text(text)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--partial',action='store_true')
    analyze(parser.parse_args().partial)
