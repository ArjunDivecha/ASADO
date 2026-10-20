"""Post-result diagnostic audit requested by the user; NOT a new selection test.

Separates holding retention and adaptive selection from allocation effects, and
tests scale-identification of raw-score ensembles without using new returns.
Frozen inputs, fits and primary outputs are untouched. No verdict is recorded.
"""
import json
import sqlite3
import numpy as np
import pandas as pd
import common as c


def cagr(r):
    return float(100*np.expm1(np.log1p(r).mean()*12))


def main():
    c.check_hashes()
    _,Y,M,dates,names,R=c.arrays()
    scores=c.control_scores(dates,names).mean(0)
    rows=[]
    for strong in [False,True]:
        original=c.control_weights(scores[60:],M[60:],strong)[c.EVAL-60:]
        fresh=np.zeros_like(original)
        for i,t in enumerate(range(c.EVAL,c.END)):
            valid=np.flatnonzero(M[t]); ix=valid[np.argsort(-scores[t,valid],kind='stable')][:8]
            w=np.arange(8,0,-1) if strong else np.ones(8)
            fresh[i,ix]=w/w.sum()
        rr=np.nan_to_num(R[c.EVAL:])
        rows.append(dict(rule='strong8' if strong else 'equal8',buffered_cagr=cagr((original*rr).sum(-1)),
                         fresh_cagr=cagr((fresh*rr).sum(-1))))
    table=pd.read_csv(c.WORK/'results/candidate_monthly.csv')
    table=table[(table['case']=='pooled90')&(table.date>=str(dates[c.EVAL].date()))]
    fixed=table.groupby('candidate').returns.apply(cagr).sort_values(ascending=False)
    db=sqlite3.connect(f'file:{c.WORK}/fits.sqlite?mode=ro',uri=True)
    scale_rows=[]
    invariant=[]
    for cut in range(c.EVAL,c.END,12):
        fits=db.execute('SELECT nrows,scores FROM fits WHERE cut=? ORDER BY draw,member',(cut,)).fetchall()
        assert len(fits)==90
        n=fits[0][0]
        bank=np.stack([np.frombuffer(blob,np.float32).reshape(2,12,n,34).astype(float) for _,blob in fits])
        mm=np.broadcast_to(M[cut:cut+n],(90,n,34))
        for k,cfg in enumerate(c.STAGE2):
            member=bank[:,1,k]
            standardized,_,sd=c.standardize(member,mm)
            raw=member.mean(0); normalized=standardized.mean(0)
            raw_w=c.allocate(c.standardize(raw,M[cut:cut+n])[0],M[cut:cut+n],cfg['family'],cfg['param'])
            normalized_w=c.allocate(c.standardize(normalized,M[cut:cut+n])[0],M[cut:cut+n],cfg['family'],cfg['param'])
            per_sd=sd[:,:,0]
            for i in range(n):
                scale_rows.append(dict(date=str(dates[cut+i].date()),config=cfg['id'],
                                       score_sd_cv=float(per_sd[:,i].std()/per_sd[:,i].mean()),
                                       max_to_median_sd=float(per_sd[:,i].max()/np.median(per_sd[:,i])),
                                       raw_vs_standardized_allocation_l1=float(abs(raw_w[i]-normalized_w[i]).sum())))
            if cut==c.EVAL:
                altered=member.copy(); altered[0]=100*altered[0]+3
                before=c.allocate(c.standardize(member[0],M[cut:cut+n])[0],M[cut:cut+n],cfg['family'],cfg['param'])
                after=c.allocate(c.standardize(altered[0],M[cut:cut+n])[0],M[cut:cut+n],cfg['family'],cfg['param'])
                ensemble=c.allocate(c.standardize(altered.mean(0),M[cut:cut+n])[0],M[cut:cut+n],cfg['family'],cfg['param'])
                invariant.append(dict(config=cfg['id'],same_individual_weights_max_error=float(abs(before-after).max()),
                                      changed_ensemble_weights_mean_l1=float(abs(raw_w-ensemble).sum(-1).mean())))
    db.close()
    out=c.WORK/'challenge_audit'; out.mkdir(exist_ok=True)
    pd.DataFrame(scale_rows).to_csv(out/'ensemble_scale.csv',index=False)
    pd.DataFrame(invariant).to_csv(out/'scale_invariance.csv',index=False)
    fixed.rename('descriptive_full_window_cagr').to_csv(out/'fixed_candidate_descriptive.csv')
    df=pd.DataFrame(scale_rows)
    summary=dict(status='DIAGNOSTIC_NOT_NEW_VERDICT',holding_rule_comparison=rows,
                 fixed_candidate_best_descriptive=dict(candidate=fixed.index[0],cagr=float(fixed.iloc[0])),
                 ensemble_scale_summary=df.groupby('config')[['score_sd_cv','max_to_median_sd','raw_vs_standardized_allocation_l1']].mean().reset_index().to_dict('records'),
                 invariance_tests=invariant,
                 note='Fixed-candidate ranking is hindsight descriptive, not an investable selection. Normalized ensemble allocations are checked without evaluating their returns. Original frozen outputs remain unchanged.')
    c.atomic(out/'summary.json',summary)
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
