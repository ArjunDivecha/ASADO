"""Independent accounting and primary allocation reconstruction, read-only inputs.

Does not call the analysis selection or weighting functions. Primary softmax uses
SciPy; sparse/entmax use an independent threshold solver; calibration uses bounded
weighted least squares. Checks every case's returns and annual decisions.
"""
import argparse
import json
import math
import sqlite3
import numpy as np
import pandas as pd
from scipy.optimize import lsq_linear
from scipy.special import softmax
import common as c


def independent_map(x, family, p):
    if family == 'positive':
        v = np.maximum(x-p, 0)
        return v/v.sum() if v.sum() > 0 else np.ones(len(x))/len(x)
    if family == 'softmax':
        return softmax(x/p)
    power = 1 if family == 'sparsemax' else 2
    z = x/(p*power)
    low, high = z.min()-1, z.max()
    for _ in range(70):
        mid = (low+high)/2
        if np.maximum(z-mid, 0).__pow__(power).sum() > 1:
            low = mid
        else:
            high = mid
    return np.maximum(z-(low+high)/2, 0)**power


def reconstruct_stage1(scores, Y, M):
    transformed = {k:np.zeros_like(scores) for k in ['cross','trailing']}
    dispersions = np.zeros(len(scores))
    for t in range(60, len(scores)):
        valid = M[t]
        x = scores[t,valid]
        centered = x-x.mean()
        dispersions[t] = np.std(x, ddof=0)
        transformed['cross'][t,valid] = centered/max(dispersions[t],1e-8)
        scale = np.sqrt(np.mean(dispersions[max(60,t-60):t]**2)) if t>60 else dispersions[t]
        transformed['trailing'][t,valid] = centered/max(scale,1e-8)
    out = np.zeros((42, c.END-c.START, 34))
    calibrations = {}
    for scale in transformed:
        u = transformed[scale]
        for t in range(c.START, c.END):
            xs, ys, sw = [], [], []
            for v in range(max(60,t-60),t):
                xs.extend(u[v,M[v]]); ys.extend(Y[v,M[v]])
                sw.extend([1/np.sqrt(M[v].sum())]*M[v].sum())
            A = np.column_stack([np.ones(len(xs)), xs])*np.array(sw)[:,None]
            b = np.array(ys)*np.array(sw)
            result = lsq_linear(A,b,bounds=([-np.inf,0],[np.inf,np.inf]),tol=1e-14,lsmr_tol=1e-14)
            assert result.success
            calibrations[scale,t] = result.x
    for k,cfg in enumerate(c.STAGE1):
        for t in range(c.START,c.END):
            x = transformed[cfg['scale']][t,M[t]]
            if cfg['family'] == 'positive':
                a,b = calibrations[cfg['scale'],t]
                # A bounded solver may retain an epsilon slope at the zero boundary.
                if b < 1e-10:
                    b = 0.
                x = a+b*x
            out[k,t-c.START,M[t]] = independent_map(x,cfg['family'],cfg['param'])
    return out


def main(partial=False):
    c.check_hashes()
    out = c.WORK/('stage1_preview' if partial else 'results')
    summary = json.loads((out/'summary.json').read_text())
    data = c.arrays()
    _, Y, M, dates, countries, R = data
    ev = np.load(out/'weights.npz', allow_pickle=False)
    monthly = pd.read_csv(out/'monthly.csv')
    stats = pd.read_csv(out/'portfolio_summary.csv')
    candidate_csv = pd.read_csv(out/'candidate_monthly.csv')
    choices = json.loads((out/'choices.json').read_text())
    ids, books = ev['candidate_ids'].tolist(), ev['book_ids'].tolist()
    checks = []
    def check(name, ok):
        if not bool(ok):
            raise AssertionError(name)
        checks.append(name)
    check('matched_dates', len(ev['dates'])==176 and ev['dates'][0]=='2012-02-01' and ev['dates'][-1]=='2026-09-01')
    check('return_surface', np.array_equal(ev['realized'], R[c.START:], equal_nan=True))
    for case in sorted(monthly['case'].unique()):
        cw = ev[case+'_candidate_weights']; bw = ev[case+'_book_weights']
        for name,w,mask in [('candidate',cw,M[c.START:]),('books',bw,M[c.EVAL:])]:
            check(case+'_'+name+'_finite_simplex', np.isfinite(w).all() and np.min(w)>=0 and
                  np.max(abs(w.sum(-1)-1))<1e-9 and np.max(abs(w*np.logical_not(mask)[None]))<1e-12)
        returns = np.sum(cw*np.nan_to_num(R[c.START:])[None],axis=-1)
        for i,k in enumerate(ids):
            saved = candidate_csv[(candidate_csv['case']==case)&(candidate_csv.candidate==k)].returns.to_numpy()
            check(case+'_candidate_returns_'+k, len(saved)==236 and np.max(abs(saved-returns[i]))<1e-12)
        for b,k in enumerate(books):
            # Scalar math.fsum independently re-derives every monthly book return.
            r = np.array([math.fsum(float(wi)*float(ri) for wi,ri in zip(w,rr) if np.isfinite(ri))
                          for w,rr in zip(bw[b],R[c.EVAL:])])
            saved = monthly[(monthly['case']==case)&(monthly.book==k)].returns.to_numpy()
            check(case+'_book_returns_'+k, np.max(abs(saved-r))<1e-12)
            wealth = math.prod(1+float(v) for v in r)
            st = stats[(stats['case']==case)&(stats.book==k)].iloc[0]
            check(case+'_wealth_'+k, abs(st.ending_wealth-wealth)<1e-10)
            check(case+'_cagr_'+k, abs(st.cagr_pct-100*(wealth**(12/176)-1))<1e-10)
        for d in [v for v in choices if v['case']==case]:
            cut = d['cut']-c.START
            objective = {k:math.fsum(math.log1p(float(v)) for v in returns[ids.index(k),cut-60:cut])/60
                         for k in d['objectives']}
            check(case+'_'+d['book']+'_objectives_'+str(cut), max(abs(objective[k]-d['objectives'][k]) for k in objective)<1e-12)
            selected = min(k for k in objective if objective[k]>=max(objective.values())-1e-12)
            check(case+'_'+d['book']+'_choice_'+str(cut), selected==d['selected'] and
                  d['train_end']==d['cut']-1 and d['train_start']==d['cut']-60)
            check(case+'_'+d['book']+'_path_'+str(cut), np.array_equal(
                bw[books.index(d['book']),cut-60:d['stop']-c.EVAL], cw[ids.index(selected),cut:d['stop']-c.START]))
    scores = c.control_scores(dates,countries).mean(0)
    independent = reconstruct_stage1(scores,Y,M)
    diff = np.max(abs(independent-ev['pooled90_candidate_weights'][:42]),axis=(1,2))
    for cfg,error in zip(c.STAGE1,diff):
        check('independent_primary_'+cfg['id'], error<1e-7)
    if not partial:
        bank = np.load(out/'mean_scores.npz')['banks'].mean(0)
        for kind,prefix in enumerate(['mse','s2']):
            for k,cfg in enumerate(c.STAGE2):
                w = np.zeros((236,34))
                for t in range(236):
                    mask = M[c.START+t]
                    x = bank[kind,k,t,mask]
                    z = (x-x.mean())/max(np.std(x),1e-8)
                    w[t,mask] = independent_map(z,cfg['family'],cfg['param'])
                saved = ev['pooled90_candidate_weights'][ids.index(prefix+'_'+cfg['id'])]
                check('independent_primary_'+prefix+'_'+cfg['id'], np.max(abs(saved-w))<1e-9)
        db = sqlite3.connect(f'file:{c.WORK}/fits.sqlite?mode=ro',uri=True)
        count = db.execute('SELECT COUNT(*) FROM fits').fetchone()[0]
        failures = db.execute('SELECT COUNT(*) FROM failures').fetchone()[0]
        rawbanks = np.load(out/'mean_scores.npz')['banks']
        for cut in c.CUTS:
            for di,draw in enumerate(c.DRAWS):
                rows=db.execute('SELECT member,nrows,scores,metadata FROM fits WHERE cut=? AND draw=? ORDER BY member',(cut,draw)).fetchall()
                check(f'ensemble_{cut}_{draw}',[r[0] for r in rows]==list(range(30)))
                tensors=[]
                for member,n,blob,metadata in rows:
                    meta=json.loads(metadata)
                    tr,va=c.split(cut,draw)
                    check(f'fit_chronology_{cut}_{draw}_{member}',
                          meta['train_indices']==tr.tolist() and meta['validation_indices']==va.tolist()
                          and meta['prediction_start']==cut and meta['prediction_stop']==cut+n
                          and meta['seed']==c.seed(cut,draw,member))
                    tensors.append(np.frombuffer(blob,np.float32).reshape(2,12,n,34).astype(float))
                independent_mean=np.stack(tensors).mean(0)
                check(f'raw_score_mean_{cut}_{draw}',np.max(abs(independent_mean-rawbanks[di,:,:,cut-c.START:cut-c.START+n]))<1e-12)
        db.close()
        check('complete_fits',count==1800 and failures==0)
        account = pd.read_csv(out/'training_accounting.csv')
        check('complete_phases', len(account)==21600 and len(account[['cut','draw','member']].drop_duplicates())==1800)
        contrasts = pd.read_csv(out/'contrasts.csv')
        check('eighteen_comparisons',len(contrasts)==18)
        for row in contrasts.itertuples():
            sub = stats[stats['case']=='pooled90'].set_index('book')
            gap = sub.loc[row.book,'cagr_pct']-sub.loc[row.control,'cagr_pct']
            check('contrast_'+row.book+'_'+row.control, abs(gap-row.cagr_gap_pp)<1e-10)
        # Rebuild each bootstrap resample as month multiplicities, independent of
        # analysis.py's direct indexing of return paths.
        primary=list(dict.fromkeys(contrasts.book))
        names=['equal8','strong8']+primary
        logreturns=np.column_stack([np.log1p(monthly[(monthly['case']=='pooled90')&(monthly.book==k)].returns.to_numpy()) for k in names])
        rng=np.random.default_rng(20261019)
        starts=rng.integers(0,176,size=(10000,15))
        multiplicities=np.zeros((10000,176))
        for j,row in enumerate(starts):
            sample=np.concatenate([np.arange(s,s+12)%176 for s in row])[:176]
            multiplicities[j]=np.bincount(sample,minlength=176)
        sampled=100*np.expm1((multiplicities@logreturns)*(12/176))
        differences=np.column_stack([sampled[:,names.index(row.book)]-sampled[:,names.index(row.control)] for row in contrasts.itertuples()])
        observed=contrasts.cagr_gap_pp.to_numpy()
        sd=differences.std(0,ddof=1)
        standardized=np.divide(differences-observed,sd,out=np.zeros_like(differences),where=sd>1e-12)
        quantile=np.quantile(np.max(abs(standardized),axis=1),.95)
        check('bootstrap_simultaneous_quantile',abs(quantile-summary['inference']['simultaneous_quantile'])<1e-10)
        for i,row in enumerate(contrasts.itertuples()):
            vals=[np.quantile(differences[:,i],.025),np.quantile(differences[:,i],.975),observed[i]-quantile*sd[i],observed[i]+quantile*sd[i]]
            check('bootstrap_intervals_'+row.book+'_'+row.control,np.max(abs(np.array(vals)-[row.ordinary_low,row.ordinary_high,row.simultaneous_low,row.simultaneous_high]))<1e-9)
        winners=[k for k in primary if (contrasts[contrasts.book==k].simultaneous_low>0).all()]
        check('registered_gate',winners==summary['inference']['passing_books'] and bool(winners)==summary['inference']['historical_gate_pass'])
    result = dict(status='passed', partial=partial, checks=checks, passed=len(checks),
                  primary_stage1_max_weight_error=float(diff.max()), independent_methods='SciPy softmax, threshold bisection, bounded weighted least squares, scalar compounding',
                  caveat='Browser validation and final archival are separate gates.')
    c.atomic(out/'numeric_validation.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='checks'},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--stage1',action='store_true')
    main(parser.parse_args().stage1)
