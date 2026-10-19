"""Post-run independent audit and presentation, never trains or changes decisions.

Reads frozen parquet, the experiment-owned SQLite cache and immutable path logs.
Writes final evidence under the experiment runtime results directory only.
"""
import collections
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import statsmodels.api as sm

ROOT=Path('/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO')
WORK=ROOT/'Data/work/experiments/nn_hillclimb_iterative'
CODE=ROOT/'Data/work/experiments/timestral_zero_shot/worktree/experiments/2026_10_nn_hillclimb'
FIXED=ROOT/'Data/work/experiments/timestral_zero_shot_209/frozen'
OUT=WORK/'results'
sys.path.insert(0,str(CODE))
import search


def interval(x,reps):
    rng=np.random.default_rng(20261018);n=len(x)
    starts=rng.integers(n,size=(reps,int(np.ceil(n/12))))
    # Independent bootstrap using block histograms instead of a gathered array.
    weights=np.zeros((reps,n),dtype=np.int16)
    for j in range(int(np.ceil(n/12))):
        for k in range(min(12,n-j*12)):
            weights[np.arange(reps),(starts[:,j]+k)%n]+=1
    return np.quantile(weights@np.asarray(x)*1200/n,[.025,.975])


def main():
    summary=json.loads((OUT/'summary.json').read_text());manifest=json.loads((WORK/'manifest.json').read_text())
    checks=[]
    def check(name,condition):
        assert bool(condition),name
        checks.append(dict(name=name,passed=True))
    check('automatic314_checks_passed',json.loads((OUT/'numeric_validation.json').read_text())['passed']==314)
    check('preregistration_hash_unchanged',hashlib.sha256((ROOT/'experiments/2026_10_nn_hillclimb/PREREG_ITERATIVE.md').read_bytes()).hexdigest()==manifest['prereg_sha256'])
    check('source_data_code_and_dependencies_unchanged',all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in manifest['source_hashes'].items()) and all(hashlib.sha256((CODE/n).read_bytes()).hexdigest()==h for n,h in manifest['code_hashes'].items()) and all(hashlib.sha256((CODE.with_name('2026_10_timestral')/n).read_bytes()).hexdigest()==h for n,h in manifest['dependency_hashes'].items()))
    check('frozen_original_sources_unchanged',all(hashlib.sha256((WORK/'frozen'/n).read_bytes()).hexdigest()==h for n,h in manifest['frozen_code_hashes'].items()))
    check('deterministic_screen_unchanged',manifest['screen']==search.screen())
    db=sqlite3.connect(f'file:{WORK}/cache.sqlite?mode=ro',uri=True)
    objectives={(o,n,c,m):v for o,n,c,m,v in db.execute('SELECT * FROM objectives')}
    def value(o,n,state):return objectives[(o,n,search.cid(state['config']),state['buffer'])]
    events=[json.loads(line) for line in (WORK/'events.jsonl').read_text().splitlines()]
    grouped=collections.defaultdict(list)
    for e in events:
        if e.get('event')=='climb':grouped[(e['outer'],e['path'])].append(e)
    check('exact78_unique_recorded_paths',len(grouped)==78)
    counters=collections.Counter();moves=0;caps=[]
    for outer in summary['outer_choices']:
        origin=outer['origin'];rows=[dict(config=c,buffer=m,objective=value(origin,3,dict(config=c,buffer=m))) for c in manifest['screen'] for m in search.BUFFER_ORDER]
        check('six_start_screen_ranking_'+origin,[search.sid(s) for s in search.starting_states(rows)]==[search.sid(p['start']) for p in outer['paths']])
        check('own_outer_json_matches_summary_'+origin,json.loads((WORK/'outer'/f'{origin[:4]}.json').read_text())==outer)
        for k,path in enumerate(outer['paths']):
            rec=grouped[(origin,k)];assert rec[-1].get('terminal')==path
            cur=path['start'];v=value(origin,10,cur);seen={search.cid(cur['config'])};accepted=[];plateau=False
            for step,e in enumerate(rec[:-1]):
                assert e['step']==step and search.sid(e['state'])==search.sid(cur) and abs(e['objective']-v)<1e-10
                adjacent=search.neighbors(cur);seen|={search.cid(s['config']) for s in adjacent}
                assert len(seen)<=192
                assert {search.sid(s) for s in adjacent}=={search.sid(r['state']) for r in e['neighbors']}
                ordered=sorted(e['neighbors'],key=lambda r:(-r['objective'],search.sid(r['state'])))
                assert ordered==e['neighbors']
                assert all(abs(r['objective']-value(origin,10,r['state']))<1e-10 for r in ordered)
                best=ordered[0]
                if 'move' in e:
                    mv=e['move'];assert best['objective']>=v+.05
                    assert mv['parent']==cur and mv['state']==best['state'] and mv['before']==v and mv['after']==best['objective']
                    accepted.append(mv);cur=mv['state'];v=mv['after']
                else:
                    assert e['stop']=='no_improvement' and best['objective']<v+.05;plateau=True
            assert accepted==path['moves'] and search.sid(cur)==search.sid(path['terminal'])
            assert len(seen)==path['models_considered'] and abs(path['objective']-v)<1e-10 and len(accepted)<=8
            if path['stop']=='no_improvement':assert plateau
            elif path['stop']=='model_budget':
                proposed=seen|{search.cid(s['config']) for s in search.neighbors(cur)}
                assert not plateau and len(proposed)>192
                caps.append(dict(origin=origin,path=k+1,moves=len(accepted),considered=len(seen),next_neighborhood_total=len(proposed)))
            else:assert path['stop']=='move_cap' and len(accepted)==8
            counters[path['stop']]+=1;moves+=len(accepted)
            check(f'complete_neighborhood_steepest_moves_and_stop_{origin}_{k+1}',True)
    check('all13_origins_and186_moves',len(summary['outer_choices'])==13 and moves==186)
    check('77_plateaus_one_honest_budget_cap',dict(counters)==dict(no_improvement=77,model_budget=1))
    import benchmark as b
    dates=b.data()[-1]
    configs={c:json.loads(body) for c,body in db.execute('SELECT * FROM configs')}
    check('all_config_ids_match_canonical_settings',all(search.cid(c)==key for key,c in configs.items()))
    seen_ok=0;seen_bad=0;failure_groups=collections.Counter()
    for key,origin,draw,member,nrows,pred,meta,status in db.execute('SELECT * FROM fits'):
        c=configs[key];cut=dates.get_loc(pd.Timestamp(origin));n=min(c['window'],cut) if c['window'] else cut
        assert draw in [0,1000,2000] and 0<=member<30 and pd.Timestamp(origin).month==2
        if status=='ok':
            m=json.loads(meta);val=max(3,int(round(.12*n)))
            a=np.frombuffer(pred,np.float32)
            assert nrows==min(12,len(dates)-cut) and a.size==nrows*34 and np.isfinite(a).all()
            assert m['fit_months']==n-val and m['validation_months']==val
            assert m['epochs']==sum(m['phase_epochs']) and all(1<=v<=300 for v in m['phase_epochs'])
            assert len(m['phase_epochs'])==(2 if c['loss'].startswith('warm') else 1)
            seen_ok+=1
        else:
            assert status=='failed' and nrows==0 and pred is None
            assert json.loads(meta)['error'] in ['Nonfinite loss','Nonfinite stopping score']
            failure_groups[key]+=1;seen_bad+=1
    check('all338513_saved_fits_finite_shape_epochs_and_past_month_counts',seen_ok==summary['completed_fits']==338513)
    check('all16_failed_fits_explicit_not_partial_success',seen_bad==summary['failed_fits']==16)
    check('fit_budget_not_exceeded',seen_ok+seen_bad<=manifest['max_fit_budget'])
    panel=pd.read_parquet(FIXED/'panel.parquet');countries=sorted(panel.country.unique())
    y=panel.pivot(index='date',columns='country',values='fwd_ret').reindex(index=dates,columns=countries).to_numpy(float)
    frozen=[]
    for draw in range(3):
        f=pd.read_parquet(FIXED/f'nn_scores_{draw}.parquet');f=f[f.model=='nn_mse']
        frozen.append(f.pivot(index='date',columns='country',values='score').reindex(index=dates,columns=countries).to_numpy(float))
    eligible=np.isfinite(np.mean(frozen,axis=0))&np.isfinite(y)
    bench=np.array([y[i,eligible[i]].mean() if eligible[i].any() else np.nan for i in range(len(dates))])
    spec=importlib.util.spec_from_file_location('frozen_original_basket',FIXED/'nn_hysteresis.py');engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    memo={}
    def draws(c,origin):
        key=(search.cid(c),origin)
        if key not in memo:
            rows=list(db.execute('SELECT draw,member,nrows,pred,status FROM fits WHERE config=? AND origin=? ORDER BY draw,member',key))
            if len(rows)!=90 or any(r[4]!='ok' for r in rows):return None
            assert [(r[0],r[1]) for r in rows]==[(d,j) for d in [0,1000,2000] for j in range(30)]
            a=[np.frombuffer(r[3],np.float32).reshape(r[2],34) for r in rows]
            memo[key]=np.stack([np.mean(a[k:k+30],axis=0) for k in [0,30,60]]).astype(float)
        return memo[key]
    def block(c,origins):
        a=[];idx=[]
        for dt in origins:
            origin=str(pd.Timestamp(dt).date());d=draws(c,origin)
            if d is None:return None,None
            start=dates.get_loc(pd.Timestamp(origin));a.extend(d.mean(axis=0));idx.extend(range(start,start+d.shape[1]))
        return np.array(a),np.array(idx)
    def original_book(scores,idx,buffer):
        ii,cc=np.nonzero(eligible[idx]);real=idx[ii]
        f=pd.DataFrame(dict(date=dates[real],country=np.array(countries)[cc],score=scores[ii,cc],fwd_ret=y[real,cc],bench_ret=bench[real],fwd_excess=y[real,cc]-bench[real]))
        return engine.build_baskets(f,8,buffer).basket_ret.to_numpy()
    choice_rows=[]
    primary_scores={};primary_buffers={};primary_draws={}
    for outer in summary['outer_choices']:
        origin=outer['origin'];prior=pd.date_range(pd.Timestamp(origin)-pd.DateOffset(years=5),periods=5,freq='12MS')
        assert prior.max()+pd.DateOffset(months=11)<pd.Timestamp(origin)
        assert max(prior)<pd.Timestamp(origin)
        baseline_scores,idx=block(search.BASE,prior);br=original_book(baseline_scores,idx,16)
        states=[r['state'] for r in outer['finalists']];scored=[]
        for state in states:
            a,jj=block(state['config'],prior);assert a is not None and np.array_equal(jj,idx)
            r=original_book(a,idx,state['buffer']);objective=float((r-bench[idx]).mean()*1200)
            assert abs(objective-value(origin,90,state))<1e-10
            scored.append((objective,search.sid(state),state,r))
        scored.sort(key=lambda x:(-x[0],x[1]));best=scored[0]
        assert search.sid(best[2])==search.sid(outer['best'])
        ci=interval(best[3]-br,2000)
        assert np.allclose(ci,outer['inner_ci95'],atol=1e-10,rtol=0)
        expected=best[2] if ci[0]>0 else dict(config=search.canonical(search.BASE),buffer=16)
        assert search.sid(expected)==search.sid(outer['chosen'])
        check('original_engine_all_finalists_ranking_bootstrap_fallback_'+origin,True)
        d=draws(expected['config'],origin);assert d is not None
        start=dates.get_loc(pd.Timestamp(origin))
        for k in range(d.shape[1]):primary_scores[start+k]=d[:,k].mean(axis=0);primary_buffers[start+k]=expected['buffer'];primary_draws[start+k]=d[:,k]
        choice_rows.append(dict(origin=origin,baseline_retained=outer['baseline_fallback'],chosen_config_id=search.cid(expected['config']),buffer=expected['buffer'],hidden='/'.join(map(str,expected['config']['hidden'])),loss=expected['config']['loss'],history_months=expected['config']['window'],dropout=expected['config']['dropout'],lr=expected['config']['lr'],weight_decay=expected['config']['weight_decay']))
    idx=np.array([i for i in sorted(primary_scores) if dates[i]>=pd.Timestamp('2014-09-01')])
    selected_scores=np.stack([primary_scores[i] for i in idx]);buffers=np.array([primary_buffers[i] for i in idx])
    def continuous(scores,buffers):
        held=set();returns=[];holds=[];changes=[]
        for row,i,m in zip(scores,idx,buffers):
            ranked=pd.Series(row,index=countries).loc[np.array(countries)[eligible[i]]].sort_values(ascending=False,kind='stable').index.tolist()
            keep=[c for rank,c in enumerate(ranked,1) if c in held and rank<=m]
            fill=[c for c in ranked if c not in held][:max(0,8-len(keep))]
            new=set(keep[:8]+fill);assert len(new)==8
            changes.append(len(new-held) if held else 0);held=new;holds.append(sorted(held))
            returns.append(float(np.mean([y[i,countries.index(c)] for c in held])))
        return np.array(returns),holds,np.array(changes)
    rets,holds,changed=continuous(selected_scores,buffers)
    old=original_book(np.mean(frozen,axis=0)[idx],idx,16)
    saved=pd.read_csv(OUT/'monthly_portfolios.csv',parse_dates=['date']);a=saved[saved.model=='Iterative NN selector'];base=saved[saved.model=='Frozen NN']
    check('primary145_dates_matched',len(idx)==145 and dates[idx].equals(pd.DatetimeIndex(a.date)) and dates[idx].equals(pd.DatetimeIndex(base.date)))
    check('independent_continuous_holdings_and_returns',np.allclose(a.basket_ret,rets,atol=1e-14,rtol=0) and np.array_equal(a.names_changed,changed))
    h=pd.read_csv(OUT/'holdings.csv',parse_dates=['date'])
    check('saved_holdings_identical_to_independent_book',all(h[h.date==dates[i]].country.sort_values().tolist()==hold for i,hold in zip(idx,holds)))
    check('original_engine_primary_baseline_reproduced',np.allclose(base.basket_ret,old,atol=1e-14,rtol=0) and abs((old-bench[idx]).mean()*1200-3.963717921039895)<1e-9)
    check('identical_equal_weight_benchmark',np.allclose(a.bench_ret,bench[idx]) and np.allclose(base.bench_ret,bench[idx]))
    pair=rets-old
    model=sm.OLS(pair,np.ones((145,1))).fit(cov_type='HAC',cov_kwds={'maxlags':6,'use_correction':False})
    check('independent_statsmodels_paired_HAC',abs(float(model.tvalues[0])-summary['paired']['nw_t'])<1e-10)
    check('independent_block_histogram10000_bootstrap',np.allclose(interval(pair,10000),summary['paired']['bootstrap']['ci95_ann_pct'],atol=1e-10,rtol=0))
    check('independent_paired_mean',abs(pair.mean()*1200-summary['paired']['mean_ann_pct'])<1e-10)
    annual=pd.DataFrame(dict(date=dates[idx],selected=rets,baseline=old,paired=pair));annual['year']=annual.date.dt.year
    annual=annual.groupby('year').agg(months=('paired','size'),selected_active_pct=('selected',lambda r:0.),paired_ann_pct=('paired',lambda r:r.mean()*1200))
    annual=annual.drop(columns='selected_active_pct').reset_index()
    # Independent summation orders can differ at machine epsilon on tied books.
    annual.loc[annual.paired_ann_pct.abs()<1e-10,'paired_ann_pct']=0.
    check('complete_year_count_and_signs',len(annual[annual.months==12])==11 and int((annual.loc[annual.months==12,'paired_ann_pct']>0).sum())==summary['paired']['positive_complete_years'])
    draw_results=[]
    d=np.stack([primary_draws[i] for i in idx],axis=1);f=np.stack(frozen)[:,idx]
    for name,which in [('draw0',[0]),('draw1000',[1]),('draw2000',[2]),('without0',[1,2]),('without1000',[0,2]),('without2000',[0,1])]:
        sr,_,_=continuous(d[which].mean(axis=0),buffers);cr,_,_=continuous(f[which].mean(axis=0),np.full(145,16));gap=float((sr-cr).mean()*1200)
        draw_results.append(dict(case=name,paired_ann_pct=gap))
    check('independent_three_draws_and_three_leave_one_out',all(r['case']==expected['case'] and abs(r['paired_ann_pct']-expected['paired_ann_pct'])<1e-10 for r,expected in zip(draw_results,summary['draw_robustness'])))
    check('baseline_retained11_years_two_alternatives',sum(r['baseline_retained'] for r in choice_rows)==11 and len({(r['chosen_config_id'],r['buffer']) for r in choice_rows})==3)
    for label,r,key in [('selected',rets,'selector'),('baseline',old,'baseline')]:
        wealth=np.r_[1.,np.cumprod(1+r)];relative=wealth/np.r_[1.,np.cumprod(1+bench[idx])]
        check('CAGR_and_initial_wealth_drawdowns_'+label,abs((wealth[-1]**(12/145)-1)*100-summary[key]['cagr_pct'])<1e-10 and abs((wealth/np.maximum.accumulate(wealth)-1).min()*100-summary[key]['max_drawdown_pct'])<1e-10 and abs((relative/np.maximum.accumulate(relative)-1).min()*100-summary[key]['max_relative_drawdown_pct'])<1e-10)
    gross_sharpe=float(rets.mean()/rets.std(ddof=1)*np.sqrt(12))
    check('gross_sharpe_diagnostic_trigger_not_met',gross_sharpe<=1.5)
    check('gate3_failure_not_claimed_significant_inferiority',summary['historical_verdict']=='DEAD' and summary['failed_gate']==3 and summary['paired']['bootstrap']['ci95_ann_pct'][0]<0<summary['paired']['bootstrap']['ci95_ann_pct'][1])
    check('all_phase_preflight_checks_recorded',json.loads((WORK/'unit_validation.json').read_text())['passed']==39 and json.loads((WORK/'baseline_validation.json').read_text())['passed']==3 and json.loads((WORK/'finalizer_smoke_validation.json').read_text())['passed']==7)
    report=dict(passed=len(checks),checks=checks,successful_fits=seen_ok,failed_fits=seen_bad,distinct_model_configs=len(configs),accepted_moves=moves,paths=78,stop_counts=dict(counters),budget_caps=caps,baseline_retained_years=11,selected_states=3,gross_sharpe=gross_sharpe,annual_tie_tolerance_pp=1e-10,complete_years=annual.to_dict('records'),source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),audited_at=datetime.now(ZoneInfo('America/Los_Angeles')).isoformat())
    (OUT/'final_audit.json').write_text(json.dumps(report,indent=2));pd.DataFrame(choice_rows).to_csv(OUT/'annual_choices.csv',index=False);annual.to_csv(OUT/'paired_by_year.csv',index=False)
    db.close();print(json.dumps({k:v for k,v in report.items() if k not in ['checks','complete_years']},indent=2))


if __name__=='__main__':main()
