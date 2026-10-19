"""Independent completed-run audit of training records and portfolio arithmetic."""
import json
import sqlite3
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import spearmanr
import common as c


def reference_books(scores,data):
    """Reconstruct fixed rules directly from date/country arrays, independently of analysis."""
    returns=data[5];mask=data[2][60:]
    rules=['equal8','mild8','steep8','broad16','invvol8']
    output={rule:np.zeros((260,34)) for rule in rules}
    held=[]
    for t in range(260):
        order=sorted(np.flatnonzero(mask[t]),key=lambda i:(-scores[t,i],i))
        survivors=[i for i in held if i in order[:16]]
        additions=[i for i in order if i not in held][:8-len(survivors)]
        held=survivors+additions
        selected=sorted(held,key=order.index)
        hist=returns[max(0,t+60-36):t+60]
        vols=[]
        for i in range(34):
            values=hist[:,i];values=values[np.isfinite(values)]
            vols.append(values.std(ddof=1) if len(values)>=12 else np.nan)
        vols=np.array(vols);vols=np.where(np.isfinite(vols),vols,np.nanmedian(vols))
        vols=np.maximum(vols,1e-4)
        for rule in rules:
            names=order[:16] if rule=='broad16' else selected
            if rule=='equal8':w=np.repeat(.125,8)
            elif rule=='mild8':w=np.array([1.35-i*.1 for i in range(8)])
            elif rule=='steep8':w=9-np.arange(1,9)
            elif rule=='broad16':w=17-np.arange(1,17)
            else:w=vols[names]**(-.5)
            output[rule][t,names]=w/w.sum()
    return output


def main():
    manifest=c.check_hashes();data=c.arrays();dates=data[3];countries=data[4]
    out=c.WORK/'results';checks=[]
    def check(name,value):
        assert value,name
        checks.append(name)
    db=sqlite3.connect(f'file:{c.WORK}/fits.sqlite?mode=ro',uri=True)
    counts=dict(db.execute('SELECT mode,COUNT(*) FROM fits GROUP BY mode'))
    check('complete_72090_fits',counts==dict(canonical=1980,soft=23400,rank=23400,warm=23310))
    states={};parents=[];epochs={};ensemble_sums={};ensemble_counts={}
    for mode,cut,draw,member,n,pred,meta in db.execute('SELECT * FROM fits ORDER BY mode,cut,draw,member'):
        j=json.loads(meta)
        expected_fit,expected_val=c.split(cut,draw,mode=='canonical')
        assert j['fit_months']==expected_fit.tolist() and j['val_months']==expected_val.tolist()
        assert j['seed']==c.seed(cut,draw,member,dates,mode=='canonical')
        assert 1<=j['best_epoch']<=j['epochs_run']<=300
        assert n==min(12,len(dates)-cut)
        arr=np.frombuffer(pred,np.float32)
        assert arr.size==n*34 and np.isfinite(arr).all()
        assert draw in c.DRAWS and member in range(30)
        key=(mode,cut,draw)
        ensemble_sums[key]=ensemble_sums.get(key,np.zeros((n,34)))+arr.reshape(n,34)
        ensemble_counts[key]=ensemble_counts.get(key,0)+1
        epochs.setdefault(mode,[]).append(j['epochs_run'])
        if j.get('state_sha256'):
            path=c.WORK/'states'/f'{draw}_{member}_{cut}.npz'
            assert c.digest(path)==j['state_sha256']
            with np.load(path,allow_pickle=False) as z:
                assert all(np.isfinite(z[k]).all() for k in z.files)
            states[(cut,draw,member)]=j['state_sha256']
        if mode=='warm':parents.append((cut,draw,member,j['parent_sha256']))
    db.close()
    check('every_fit_seed_split_shape_epoch_finite',True)
    check('all_ensembles_have_30_distinct_members',all(n==30 for n in ensemble_counts.values()))
    check('all_warm_parent_hashes_match_saved_states',all(states[(cut-1,d,m)]==sha for cut,d,m,sha in parents))
    check('all_23400_chain_states_verified',len(states)==23400)
    series=dict(np.load(out/'scores.npz',allow_pickle=False))
    origins=json.loads((out/'model_origins.json').read_text())
    for key,s in series.items():
        assert s.shape==(3,260,34) and np.isfinite(s).all()
        step=int(key.split('_')[-1][:-1])
        assert origins[key]==[60+(i//step)*step for i in range(260)]
        assert all(o<=60+i and 60+i-o<step for i,o in enumerate(origins[key]))
        for t,origin in enumerate(origins[key]):
            mode=key.split('_')[0]
            if mode=='warm' and origin==60:mode='soft'
            for di,draw in enumerate(c.DRAWS):
                expected=ensemble_sums[(mode,origin,draw)][60+t-origin]/30
                assert np.max(abs(expected-s[di,t]))<1e-6,(key,t,draw)
        check('every_saved_score_reconstructed_'+key,True)
    check('eight_complete_chronological_schedules',len(series)==8)
    for kind in ['soft','rank']:
        for step in [3,12]:
            check(f'shared_origin_identity_{kind}_{step}',np.array_equal(series[f'{kind}_{step}m'][:,::step],series[f'{kind}_1m'][:,::step]))
    check('warm_first_origin_identical_to_fresh',np.array_equal(series['warm_1m'][:,0],series['soft_1m'][:,0]))
    old=c.control_scores(dates,countries)[:,60:]
    check('canonical_saved_scores_match_frozen',np.nanmax(abs(series['canonical_12m']-old))<1e-5)
    monthly=pd.read_csv(out/'monthly.csv',parse_dates=['date'])
    holdings=pd.read_csv(out/'holdings.csv',parse_dates=['date'])
    table=pd.read_csv(out/'portfolio_summary.csv').set_index('book')
    universe=pd.MultiIndex.from_product([dates[60:],countries],names=['date','country'])
    target=data[6].set_index(['date','country']).fwd_ret.reindex(universe).to_numpy().reshape(260,34)
    bench=np.nanmean(target,axis=1)
    for key,g in monthly.groupby('book',sort=False):
        g=g.sort_values('date');s=series[key.split('/')[0]].mean(axis=0)
        W=holdings[holdings.book==key].pivot(index='date',columns='country',values='weight').reindex(index=dates[60:],columns=countries).fillna(0).to_numpy()
        assert W.shape==(260,34) and np.max(abs(W.sum(axis=1)-1))<1e-12
        assert np.all(W[~data[2][60:]]==0)
        reconstructed=np.nansum(W*target,axis=1)
        check('saved_holdings_return_replay_'+key,np.max(abs(reconstructed-g.returns.to_numpy()))<1e-12)
        assert np.max(abs(g.benchmark.to_numpy()-bench))<1e-12
        assert np.max(abs(g.active.to_numpy()-(reconstructed-bench)))<1e-12
        x=g.active.to_numpy()
        check('absolute_and_paired_labels_'+key,
              abs(x.mean()*1200-table.loc[key,'mean_ann_pct'])<1e-10 and
              abs(g.paired.mean()*1200-table.loc[key,'paired_ann_pct'])<1e-10)
        wealth=np.exp(np.r_[0,np.log1p(reconstructed).cumsum()])
        benchmark_wealth=np.exp(np.r_[0,np.log1p(bench).cumsum()])
        relative=wealth/benchmark_wealth
        independent_metrics=dict(
            cagr_pct=np.expm1(np.log1p(reconstructed).mean()*12)*100,
            benchmark_cagr_pct=np.expm1(np.log1p(bench).mean()*12)*100,
            ir=x.mean()/x.std(ddof=1)*np.sqrt(12),
            tracking_error_pct=x.std(ddof=1)*np.sqrt(12)*100,
            max_drawdown_pct=min(wealth[i]/max(wealth[:i+1])-1 for i in range(261))*100,
            max_relative_drawdown_pct=min(relative[i]/max(relative[:i+1])-1 for i in range(261))*100,
            effective_holdings=np.mean(1/np.square(W).sum(axis=1)),maximum_weight=W.max())
        check('independent_risk_and_compounding_'+key,
              all(abs(table.loc[key,k]-v)<1e-10 for k,v in independent_metrics.items()))
        reference=sm.OLS(x,np.ones((260,1))).fit(cov_type='HAC',cov_kwds={'maxlags':6,'use_correction':False})
        check('independent_hac_'+key,abs(reference.tvalues[0]-table.loc[key,'nw_t'])<1e-10)
        if key.endswith('/equal8'):
            p=data[6][data[6].date>=dates[60]].copy()
            mi=dates[60:].get_indexer(p.date);ci=pd.Index(countries).get_indexer(p.country)
            p['score']=s[mi,ci]
            ref=c.basket_engine()(p,8,16)
            check('original_basket_engine_'+key,np.max(abs(ref.basket_ret.to_numpy()-reconstructed))<1e-12)
    check('40_complete_monthly_books',len(monthly)==40*260)
    contrast=pd.read_csv(out/'contrasts.csv')
    check('77_registered_contrasts',len(contrast)==77)
    # Independent resampling reconstructs the marginal bootstrap with explicit indices.
    rng=np.random.default_rng(20261019)
    start=rng.integers(0,260,size=(10000,22))
    ix=((start[:,:,None]+np.arange(12))%260).reshape(10000,-1)[:,:260]
    pivot=monthly.pivot(index='date',columns='book',values='active').sort_index()
    D=[]
    for _,row in contrast.iterrows():
        label=row.contrast.removeprefix('mechanism: ')
        left,right=label.split(' minus ')
        x=(pivot[left]-pivot[right]).to_numpy();D.append(x)
        lo,hi=np.quantile(x[ix].mean(axis=1)*1200,[.025,.975])
        assert abs(lo-row.bootstrap_low)<1e-10 and abs(hi-row.bootstrap_high)<1e-10
    check('all_marginal_bootstrap_intervals_independent',True)
    D=np.stack(D,axis=1);boot=D[ix].mean(axis=1)*1200
    mu=D.mean(axis=0)*1200;se=boot.std(axis=0,ddof=1);nz=se>1e-10
    z=np.zeros_like(boot);z[:,nz]=(boot[:,nz]-mu[nz])/se[nz]
    critical=np.quantile(abs(z).max(axis=1),.95)
    check('simultaneous_intervals_independent',np.max(abs(contrast.simultaneous_low-(mu-critical*se)))<1e-9 and np.max(abs(contrast.simultaneous_high-(mu+critical*se)))<1e-9)
    rank=pd.read_csv(out/'rank_diagnostics.csv').set_index('model')
    for key,s in series.items():
        scores=s.mean(axis=0);ic=[]
        for t in range(260):
            mask=data[2][t+60]
            sv=scores[t,mask];yv=data[1][t+60,mask]
            ic.append(spearmanr(sv,yv).statistic if np.ptp(sv)>0 and np.ptp(yv)>0 else 0.)
        check('rank_ic_independent_'+key,abs(np.mean(ic)-rank.loc[key,'rank_ic'])<1e-12)
    summary=json.loads((out/'summary.json').read_text())
    robust=pd.read_csv(out/'draw_robustness.csv');eras=pd.read_csv(out/'eras.csv')
    cases={'pooled':[0,1,2],'draw0':[0],'draw1000':[1],'draw2000':[2],
           'without0':[1,2],'without1000':[0,2],'without2000':[0,1]}
    baseline_cases={}
    for case,indices in cases.items():
        W=reference_books(series['canonical_12m'][indices].mean(axis=0),data)['equal8']
        baseline_cases[case]=np.nansum(W*target,axis=1)-bench
    for key,s in series.items():
        for case,indices in cases.items():
            refs=reference_books(s[indices].mean(axis=0),data)
            for rule,W in refs.items():
                label=key+'/'+rule
                active=np.nansum(W*target,axis=1)-bench
                if case=='pooled':
                    saved=holdings[holdings.book==label].pivot(index='date',columns='country',values='weight').reindex(index=dates[60:],columns=countries).fillna(0).to_numpy()
                    assert np.max(abs(saved-W))<1e-10,(label,case)
                else:
                    row=robust[(robust.book==label)&(robust['case']==case)].iloc[0]
                    assert abs(active.mean()*1200-row.active_ann_pct)<1e-10,(label,case)
                    assert abs((active-baseline_cases[case]).mean()*1200-row.paired_ann_pct)<1e-10
            check('independent_rules_and_draws_'+key+'_'+case,True)
    winners=[]
    for key,row in table.iterrows():
        if key=='canonical_12m/equal8':continue
        rr=robust[robust.book==key]
        ee=eras[(eras.book==key)&eras.era.isin(['2005_2014','2015_2026'])]
        passed=(row.paired_ann_pct>=.5 and row.simultaneous_low>0 and
                (rr[rr['case'].str.startswith('draw')].paired_ann_pct>0).sum()>=2 and
                (rr[rr['case'].str.startswith('without')].paired_ann_pct>0).all() and
                (ee.paired_ann_pct>0).all())
        assert bool(passed)==bool(row.historical_gate_pass)
        if passed:winners.append(key)
    check('registered_gate_verdict_recomputed',winners==summary['passed_books'])
    check('training_hashes_unchanged',c.check_hashes()==manifest)
    c.atomic(out/'audit.json',dict(passed=len(checks),checks=checks,
             counts=counts,epochs={k:dict(mean=float(np.mean(v)),max=int(max(v)),at_cap=int(sum(x==300 for x in v))) for k,v in epochs.items()}))
    print(json.dumps(dict(passed=len(checks),verdict=summary['historical_verdict'])))


if __name__=='__main__':main()
