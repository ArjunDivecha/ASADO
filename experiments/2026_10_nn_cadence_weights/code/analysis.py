"""Fixed portfolio/statistical evaluation of registered cadence experiment.

Reads frozen panel and completed experiment SQLite. Writes own results only.
No fitting, no selection on outcomes, no production access. Version1,2026-10-19.
"""
import argparse
import json
import sqlite3
import numpy as np
import pandas as pd
from scipy.stats import rankdata
import common as c

RULES=['equal8','mild8','steep8','broad16','invvol8']
OUT=c.WORK/'results'


def nw(x,lag=6):
    x=np.asarray(x,float);n=len(x);u=x-x.mean()
    variance=float(u@u/n)
    for k in range(1,min(lag,n-1)+1):
        variance+=2*(1-k/(lag+1))*float(u[k:]@u[:-k]/n)
    se=np.sqrt(max(0,variance)/n)
    return dict(mean_ann_pct=float(x.mean()*1200),nw_t=float(x.mean()/se) if se>1e-14 else 0.,
                se_ann_pct=float(se*1200))


def block_weights(n,reps=10000):
    rng=np.random.default_rng(20261019)
    starts=rng.integers(0,n,size=(reps,int(np.ceil(n/12))))
    weights=np.zeros((reps,n),np.int16)
    for j in range(starts.shape[1]):
        for k in range(min(12,n-j*12)):
            weights[np.arange(reps),(starts[:,j]+k)%n]+=1
    assert np.all(weights.sum(axis=1)==n)
    return weights.astype(float)/n


def simultaneous(pairs):
    names=list(pairs);matrix=np.stack([pairs[k] for k in names],axis=1)
    B=block_weights(len(matrix));boot=B@matrix*1200
    mu=matrix.mean(axis=0)*1200
    se=boot.std(axis=0,ddof=1)
    active=se>1e-10
    z=np.zeros_like(boot)
    z[:,active]=(boot[:,active]-mu[active])/se[active]
    q=float(np.quantile(np.abs(z).max(axis=1),.95))
    records=[]
    for i,key in enumerate(names):
        rec=dict(contrast=key,**nw(matrix[:,i]),bootstrap_low=float(np.quantile(boot[:,i],.025)),
                 bootstrap_high=float(np.quantile(boot[:,i],.975)),
                 simultaneous_low=float(mu[i]-q*se[i]),simultaneous_high=float(mu[i]+q*se[i]))
        records.append(rec)
    return pd.DataFrame(records),q


def volatilities(R):
    frame=pd.DataFrame(R)
    vol=frame.rolling(36,min_periods=12).std(ddof=1).shift(1).to_numpy()
    for t in range(len(vol)):
        valid=vol[t][np.isfinite(vol[t])]
        if len(valid):
            vol[t]=np.where(np.isfinite(vol[t]),vol[t],np.median(valid))
    return np.maximum(vol,1e-4)


def weights(scores,eligible,rule,vol=None):
    n,N=scores.shape;W=np.zeros((n,N));held=set()
    for t in range(n):
        names=np.flatnonzero(eligible[t])
        order=names[np.argsort(-scores[t,names],kind='stable')]
        if rule in ['broad16','equal16']:
            choose=order[:16]
            w=np.arange(16,0,-1,dtype=float) if rule=='broad16' else np.ones(16)
        else:
            keep=[i for i in order[:16] if i in held]
            fill=[i for i in order if i not in held][:max(0,8-len(keep))]
            held=set(keep[:8]+fill)
            choose=np.array([i for i in order if i in held])
            assert len(choose)==8
            if rule=='equal8':w=np.ones(8)
            elif rule=='mild8':w=np.linspace(1.35,.65,8)
            elif rule=='steep8':w=np.arange(8,0,-1,dtype=float)
            elif rule=='invvol8':
                assert vol is not None and np.isfinite(vol[t,choose]).all()
                w=1/np.sqrt(vol[t,choose])
            else:raise ValueError(rule)
        W[t,choose]=w/w.sum()
    assert np.max(np.abs(W.sum(axis=1)-1))<1e-12
    assert (W>=0).all() and (W[~eligible]==0).all()
    return W


def book(scores,R,eligible,rule,vol):
    W=weights(scores,eligible,rule,vol)
    bench=np.nanmean(R,axis=1)
    ret=(W*np.nan_to_num(R,nan=0)).sum(axis=1)
    return dict(weights=W,returns=ret,active=ret-bench,benchmark=bench)


def metrics(b):
    x=b['active'];r=b['returns'];bench=b['benchmark'];W=b['weights']
    wealth=np.r_[1,np.cumprod(1+r)];rel=wealth/np.r_[1,np.cumprod(1+bench)]
    sd=x.std(ddof=1)
    return dict(**nw(x),cagr_pct=float((wealth[-1]**(12/len(x))-1)*100),
                benchmark_cagr_pct=float((np.prod(1+bench)**(12/len(x))-1)*100),
                ir=float(x.mean()/sd*np.sqrt(12)),tracking_error_pct=float(sd*np.sqrt(12)*100),
                max_drawdown_pct=float((wealth/np.maximum.accumulate(wealth)-1).min()*100),
                max_relative_drawdown_pct=float((rel/np.maximum.accumulate(rel)-1).min()*100),
                effective_holdings=float(np.mean(1/(W*W).sum(axis=1))),
                maximum_weight=float(W.max()),target_weight_turnover_ann_pct=float(np.abs(np.diff(W,axis=0)).sum(axis=1).mean()*.5*1200),
                positive_month_fraction=float((x>0).mean()))


def ranks(scores,Y,eligible):
    ics=[];precision=[]
    for s,y,m in zip(scores,Y,eligible):
        a=rankdata(s[m]);b=rankdata(y[m]);a-=a.mean();b-=b.mean()
        den=np.sqrt((a*a).sum()*(b*b).sum())
        ics.append(float(a@b/den) if den else 0)
        precision.append(len(set(np.argsort(s[m])[-8:]) & set(np.argsort(y[m])[-8:]))/8)
    return np.array(ics),np.array(precision)


def load_banks(db):
    banks={}
    for mode,cuts in [('canonical',range(60,320,12)),('soft',range(60,320)),('rank',range(60,320)),('warm',range(61,320))]:
        bank=np.full((260,3,12,34),np.nan,np.float32)
        for cut in cuts:
            for di,d in enumerate(c.DRAWS):
                rows=list(db.execute('SELECT nrows,pred FROM fits WHERE mode=? AND cut=? AND draw=? ORDER BY member',(mode,cut,d)))
                assert len(rows)==30,(mode,cut,d,len(rows))
                arrays=[np.frombuffer(blob,np.float32).reshape(n,34) for n,blob in rows]
                value=np.mean(arrays,axis=0)
                bank[cut-60,di,:len(value)]=value
        banks[mode]=bank
    banks['warm'][0]=banks['soft'][0]
    return banks


def schedules(banks):
    out={};origins={}
    for mode,steps in [('canonical',[12]),('soft',[12,3,1]),('rank',[12,3,1]),('warm',[1])]:
        for step in steps:
            key=f'{mode}_{step}m'
            series=np.empty((3,260,34),float);used=[]
            for t in range(260):
                origin=t//step*step;offset=t-origin
                series[:,t]=banks[mode][origin,:,offset]
                used.append(origin+60)
            assert np.isfinite(series).all()
            out[key]=series;origins[key]=used
    return out,origins


def main():
    c.check_hashes()
    assert (c.WORK/'needs_analysis.json').exists()
    data=c.arrays();dates=data[3][60:];countries=data[4];R=data[5][60:];M=data[2][60:]
    vol=volatilities(data[5])[60:]
    db=sqlite3.connect(f'file:{c.WORK}/fits.sqlite?mode=ro',uri=True)
    banks=load_banks(db);db.close()
    series,origins=schedules(banks)
    OUT.mkdir(exist_ok=True)
    np.savez_compressed(OUT/'scores.npz',**series)
    c.atomic(OUT/'model_origins.json',origins)
    update_rows=[]
    for mode in ['soft','rank','warm']:
        for t in range(1,260):
            old=banks[mode][t-1,:,0].mean(axis=0)
            old_on_current=banks[mode][t-1,:,1].mean(axis=0)
            fresh=banks[mode][t,:,0].mean(axis=0)
            m=M[t]&M[t-1]
            def corr(a,b):
                ar=rankdata(a[m]);br=rankdata(b[m])
                return float(np.corrcoef(ar,br)[0,1])
            def top(a):return set(np.flatnonzero(m)[np.argsort(a[m])[-8:]])
            update_rows.append(dict(model=mode,date=str(dates[t].date()),
                       features_only_rank_correlation=corr(old,old_on_current),
                       refit_only_rank_correlation=corr(old_on_current,fresh),
                       features_only_top8_changes=len(top(old_on_current)-top(old)),
                       refit_only_top8_changes=len(top(fresh)-top(old_on_current))))
    pd.DataFrame(update_rows).to_csv(OUT/'update_diagnostics.csv',index=False)
    pooled={k:v.mean(axis=0) for k,v in series.items()}
    books={f'{k}/{r}':book(s,R,M,r,vol) for k,s in pooled.items() for r in RULES}
    baseline=books['canonical_12m/equal8']
    pairs={f'{key} minus canonical_12m/equal8':b['active']-baseline['active'] for key,b in books.items() if key!='canonical_12m/equal8'}
    mechanism=[]
    for a,b in [('soft_1m','soft_12m'),('soft_3m','soft_12m'),('rank_12m','soft_12m'),
                ('rank_3m','soft_3m'),('rank_1m','soft_1m'),('warm_1m','soft_1m')]:
        label=f'mechanism: {a}/equal8 minus {b}/equal8'
        pairs[label]=books[a+'/equal8']['active']-books[b+'/equal8']['active'];mechanism.append(label)
    for k in series:
        for r in RULES[1:]:
            label=f'mechanism: {k}/{r} minus {k}/equal8'
            pairs[label]=books[k+'/'+r]['active']-books[k+'/equal8']['active'];mechanism.append(label)
    assert len(pairs)==77 and len(mechanism)==38
    contrasts,q=simultaneous(pairs)
    contrasts.to_csv(OUT/'contrasts.csv',index=False)
    contrast_map=contrasts.set_index('contrast').to_dict('index')
    cases={'draw0':[0],'draw1000':[1],'draw2000':[2],'without0':[1,2],'without1000':[0,2],'without2000':[0,1]}
    robust=[];rank_rows=[];monthly=[];holdings=[];table=[];annual=[];eras=[]
    base_cases={case:book(series['canonical_12m'][ix].mean(axis=0),R,M,'equal8',vol)['active'] for case,ix in cases.items()}
    for key,b in books.items():
        mode,rule=key.split('/')
        row=dict(book=key,**metrics(b));gap=b['active']-baseline['active']
        row['paired_ann_pct']=float(gap.mean()*1200)
        if key!='canonical_12m/equal8':
            paired=contrast_map[f'{key} minus canonical_12m/equal8']
            row.update({('paired_'+k if k in ['mean_ann_pct','nw_t','se_ann_pct'] else k):v for k,v in paired.items()})
        for case,ix in cases.items():
            cb=book(series[mode][ix].mean(axis=0),R,M,rule,vol)
            robust.append(dict(book=key,case=case,active_ann_pct=float(cb['active'].mean()*1200),paired_ann_pct=float((cb['active']-base_cases[case]).mean()*1200)))
        rg=[r for r in robust if r['book']==key]
        draw_pass=sum(r['paired_ann_pct']>0 for r in rg if r['case'].startswith('draw'))>=2
        loo_pass=all(r['paired_ann_pct']>0 for r in rg if r['case'].startswith('without'))
        era_pass=all(gap[mask].mean()>0 for mask in [dates.year<=2014,dates.year>=2015])
        row['historical_gate_pass']=bool(key!='canonical_12m/equal8' and row['paired_ann_pct']>=.5 and row['simultaneous_low']>0 and draw_pass and loo_pass and era_pass)
        table.append(row)
        for t,dt in enumerate(dates):
            monthly.append(dict(book=key,date=str(dt.date()),returns=float(b['returns'][t]),benchmark=float(b['benchmark'][t]),active=float(b['active'][t]),paired=float(gap[t])))
            for i in np.flatnonzero(b['weights'][t]):
                holdings.append(dict(book=key,date=str(dt.date()),country=countries[i],weight=float(b['weights'][t,i])))
        for year in sorted(set(dates.year)):
            ix=dates.year==year
            annual.append(dict(book=key,year=int(year),months=int(ix.sum()),active_ann_pct=float(b['active'][ix].mean()*1200),paired_ann_pct=float(gap[ix].mean()*1200)))
        for name,ix in [('2005_2014',dates.year<=2014),('2015_2026',dates.year>=2015),('2020_2026',dates.year>=2020),('2014_09_2026_09',dates>=pd.Timestamp('2014-09-01'))]:
            sub={k:v[ix] for k,v in b.items()}
            eras.append(dict(book=key,era=name,months=int(ix.sum()),paired_ann_pct=float(gap[ix].mean()*1200),**metrics(sub)))
    for key,s in pooled.items():
        ic,prec=ranks(s,data[1][60:],M)
        rank_rows.append(dict(model=key,rank_ic=float(ic.mean()),rank_ic_nw_t=nw(ic)['nw_t'],precision8=float(prec.mean())))
    pd.DataFrame(table).to_csv(OUT/'portfolio_summary.csv',index=False)
    pd.DataFrame(monthly).to_csv(OUT/'monthly.csv',index=False)
    pd.DataFrame(holdings).to_csv(OUT/'holdings.csv',index=False)
    pd.DataFrame(annual).to_csv(OUT/'annual.csv',index=False)
    pd.DataFrame(eras).to_csv(OUT/'eras.csv',index=False)
    pd.DataFrame(robust).to_csv(OUT/'draw_robustness.csv',index=False)
    pd.DataFrame(rank_rows).to_csv(OUT/'rank_diagnostics.csv',index=False)
    # These sensitivities were fixed before results, not selectable candidate rules.
    sensitivity=[];recent=dates>=pd.Timestamp('2014-09-01')
    reset_base=book(pooled['canonical_12m'][recent],R[recent],M[recent],'equal8',vol[recent])
    for key,s in pooled.items():
        broad=book(s,R,M,'equal16',vol)
        sensitivity.append(dict(model=key,diagnostic='equal16_full',**metrics(broad)))
        for rule in RULES:
            b=book(s[recent],R[recent],M[recent],rule,vol[recent])
            sensitivity.append(dict(model=key,rule=rule,diagnostic='recent_reset',paired_ann_pct=float((b['active']-reset_base['active']).mean()*1200),**metrics(b)))
    pd.DataFrame(sensitivity).to_csv(OUT/'sensitivities.csv',index=False)
    winners=[r['book'] for r in table if r['historical_gate_pass']]
    summary=dict(registration=c.check_hashes()['registration'],status='awaiting_independent_validation',
                 historical_verdict='WATCH' if winners else 'DEAD',passed_books=winners,
                 months=260,period='2005-02 to 2026-09',primary_baseline=metrics(baseline),
                 total_fits=c.TOTAL,portfolio_count=40,comparison_count=77,simultaneous_critical=q,
                 forward_confirmation='NOT_RUN',production_changed=False,
                 caveats=['Known historical sample, screened inputs and revised data; no untouched holdout.',
                          'Eligible universe32/33/34 follows frozen inception schedule.',
                          'Warm starting retains information older than60 months.',
                          'Gross index-close results; no executable ETF performance claim.'])
    c.atomic(OUT/'summary.json',summary)
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
