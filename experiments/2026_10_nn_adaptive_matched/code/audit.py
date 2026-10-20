"""Independent normalization, state, selection, return and inference audit.

Does not call the evaluator's candidate/step/selection/inference functions.
SciPy calibration and bisection maps independently reconstruct all portfolios.
"""
import json
import math
import sqlite3
import numpy as np
import pandas as pd
from scipy.optimize import lsq_linear
from scipy.special import softmax
import matched as m


def norm(x,mask):
    a=np.where(mask,x,np.nan)
    mean=np.nanmean(a,axis=-1,keepdims=True)
    sd=np.nanstd(a,axis=-1,keepdims=True,ddof=0)
    return np.where(mask,(x-mean)/np.maximum(sd,1e-8),0.)


def map_weights(x,family,p):
    if family=='positive':
        v=np.maximum(x-p,0)
        return v/v.sum() if v.sum()>0 else np.ones(len(x))/len(x)
    if family=='softmax':return softmax(x/p)
    power=1 if family=='sparsemax' else 2
    z=x/(p*power);lo=z.min()-1;hi=z.max()
    for _ in range(60):
        mid=(lo+hi)/2
        if (np.maximum(z-mid,0)**power).sum()>1:lo=mid
        else:hi=mid
    return np.maximum(z-(lo+hi)/2,0)**power


def inputs(canonical,models,data):
    _,Y,M,_,_,_=data
    cross=np.zeros_like(canonical);trailing=np.zeros_like(canonical);sd=np.zeros(260)
    for i,row in enumerate(canonical):
        mask=M[i+60];v=row[mask];centered=v-v.mean();sd[i]=v.std(ddof=0)
        cross[i,mask]=centered/max(sd[i],1e-8)
        scale=np.sqrt(np.mean(sd[max(0,i-60):i]**2)) if i else sd[i]
        trailing[i,mask]=centered/max(scale,1e-8)
    transforms={'cross':cross,'trailing':trailing}
    calibration={}
    for scale,u in transforms.items():
        for i in range(24,260):
            xx=[];yy=[];sw=[]
            for j in range(max(0,i-60),i):
                valid=M[j+60];xx.extend(u[j,valid]);yy.extend(Y[j+60,valid]);sw.extend([1/np.sqrt(valid.sum())]*valid.sum())
            a=np.column_stack([np.ones(len(xx)),xx])*np.asarray(sw)[:,None]
            b=np.asarray(yy)*np.asarray(sw)
            fit=lsq_linear(a,b,bounds=([-np.inf,0],[np.inf,np.inf]),method='bvls',tol=1e-14)
            assert fit.success
            calibration[scale,i]=fit.x
    configs=[];values=[];ranks=[]
    for cfg in m.c.STAGE1:
        configs.append(cfg.copy());u=transforms[cfg['scale']]
        if cfg['family']=='positive':
            v=[]
            for i in range(24,260):
                a,b=calibration[cfg['scale'],i]
                v.append(a+b*u[i])
            values.append(v)
        else:values.append(u[24:])
        ranks.append(canonical[24:])
    for kind,prefix in enumerate(['mse','s2']):
        for k,cfg in enumerate(m.c.STAGE2):
            configs.append(dict(cfg,id=prefix+'_'+cfg['id']))
            values.append(norm(models[kind,k],M[84:]));ranks.append(models[kind,k])
    for name in ['equal8','strong8']:
        configs.append(dict(id='base_'+name,family=name,param=0))
        values.append(canonical[24:]);ranks.append(canonical[24:])
    return configs,np.asarray(values),np.asarray(ranks)


def independent_path(configs,values,scores,mask,chosen,arm):
    held=set();weights=np.zeros((len(mask),34))
    for t,index in enumerate(chosen):
        cfg=configs[index]
        order=sorted(np.flatnonzero(mask[t]).tolist(),key=lambda j:(-scores[index,t,j],j))
        if arm=='retained8':
            keep=[j for j in order[:16] if j in held]
            add=[j for j in order if j not in held][:8-len(keep)]
            held=set(keep+add);use=[j for j in order if j in held]
        elif cfg['family'] in ['equal8','strong8']:use=order[:8]
        else:use=order
        if cfg['family']=='equal8':w=np.ones(8)/8
        elif cfg['family']=='strong8':w=np.arange(8,0,-1,dtype=float)/36
        else:w=map_weights(values[index,t,use],cfg['family'],cfg['param'])
        weights[t,use]=w
    return weights


def main():
    manifest=m.check();out=m.WORK/'results'
    data=m.c.arrays();_,Y,M,dates,countries,R=data
    ev=np.load(out/'weights.npz',allow_pickle=False)
    banks=np.load(out/'normalized_scores.npz',allow_pickle=False)
    monthly=pd.read_csv(out/'monthly.csv');table=pd.read_csv(out/'portfolio_summary.csv')
    candidate_csv=pd.read_csv(out/'candidate_monthly.csv')
    choices=json.loads((out/'choices.json').read_text());summary=json.loads((out/'summary.json').read_text())
    bookids=ev['book_ids'].tolist();ids=ev['candidate_ids'].tolist()
    tests=[];max_weight_error=0.
    def check(name,ok):
        if not bool(ok):raise AssertionError(name)
        tests.append(name)
    check('dates',len(ev['dates'])==176 and ev['dates'][0]=='2012-02-01' and ev['dates'][-1]=='2026-09-01')
    check('return_surface',np.array_equal(ev['realized'],R[84:],equal_nan=True))
    canonical=np.zeros_like(banks['canonical']);direct=np.zeros_like(banks['models'])
    db=sqlite3.connect(f'file:{m.WORK}/members.sqlite?mode=ro',uri=True)
    try:
        for source,mode,expected in [(m.CANONICAL/'fits.sqlite','canonical',1980),(m.PARENT/'fits.sqlite','direct',1800)]:
            original=sqlite3.connect(f'file:{source}?mode=ro',uri=True)
            try:
                query="SELECT cut,draw,member,nrows,pred,meta FROM fits WHERE mode='canonical' ORDER BY cut,draw,member" if mode=='canonical' else 'SELECT cut,draw,member,nrows,scores,metadata FROM fits ORDER BY cut,draw,member'
                saved=original.execute(query).fetchall()
            finally:original.close()
            copied=db.execute(f'SELECT * FROM {mode} ORDER BY cut,draw,member').fetchall()
            check('exact_cache_snapshot_'+mode,saved==copied and len(saved)==expected)
        for cut in range(60,320,12):
            for di,draw in enumerate(m.c.DRAWS):
                rows=db.execute('SELECT member,nrows,pred FROM canonical WHERE cut=? AND draw=? ORDER BY member',(cut,draw)).fetchall()
                check(f'canonical_members_{cut}_{draw}',[r[0] for r in rows]==list(range(30)))
                n=rows[0][1]
                vals=np.stack([np.frombuffer(blob,np.float32).reshape(n,34).astype(float) for _,_,blob in rows])
                mean=norm(vals,np.broadcast_to(M[cut:cut+n],vals.shape)).mean(0)
                canonical[di,cut-60:cut-60+n]=mean
        for cut in m.c.CUTS:
            for di,draw in enumerate(m.c.DRAWS):
                rows=db.execute('SELECT member,nrows,scores,metadata FROM direct WHERE cut=? AND draw=? ORDER BY member',(cut,draw)).fetchall()
                check(f'direct_members_{cut}_{draw}',[r[0] for r in rows]==list(range(30)))
                n=rows[0][1];vals=[]
                for member,_,blob,metadata in rows:
                    record=json.loads(metadata);tr,va=m.c.split(cut,draw)
                    check(f'fit_chronology_{cut}_{draw}_{member}',record['train_indices']==tr.tolist() and record['validation_indices']==va.tolist() and max(tr.max(),va.max())<cut)
                    vals.append(np.frombuffer(blob,np.float32).reshape(2,12,n,34).astype(float))
                vals=np.asarray(vals);mean=norm(vals,np.broadcast_to(M[cut:cut+n],vals.shape)).mean(0)
                direct[di,:,:,cut-84:cut-84+n]=mean
    finally:db.close()
    check('canonical_normalized_means',np.max(abs(canonical-banks['canonical']))<1e-12)
    check('direct_normalized_means',np.max(abs(direct-banks['models']))<1e-12)
    for ci,(case,ix) in enumerate(m.CASES.items()):
        configs,values,ranks=inputs(canonical[ix].mean(0),direct[ix].mean(0),data)
        check('ids_'+case,[v['id'] for v in configs]==ids)
        for arm in m.ARMS:
            m.progress('independent_numerical_audit',case=case,arm=arm,completed_cases=ci,total_cases=7)
            cw=ev[f'{case}_{arm}_candidate_weights'];bw=ev[f'{case}_{arm}_book_weights']
            for kind,w,mask in [('candidate',cw,M[84:]),('book',bw,M[144:])]:
                check(f'{case}_{arm}_{kind}_simplex',np.isfinite(w).all() and np.min(w)>=0 and np.max(abs(w.sum(-1)-1))<1e-9 and np.max(abs(w*np.logical_not(mask)[None]))<1e-12)
            for k,cfg in enumerate(configs):
                expected=independent_path(configs,values,ranks,M[84:],np.full(236,k),arm)
                error=float(np.max(abs(cw[k]-expected)));max_weight_error=max(max_weight_error,error)
                check(f'{case}_{arm}_candidate_weights_{cfg["id"]}',error<1e-7)
            candidate_returns=(cw*np.nan_to_num(R[84:])[None]).sum(-1)
            subset=candidate_csv[(candidate_csv['case']==case)&(candidate_csv.arm==arm)]
            for k,key in enumerate(ids):
                saved=subset[subset.candidate==key].returns.to_numpy()
                check(f'{case}_{arm}_candidate_returns_{key}',len(saved)==236 and np.max(abs(saved-candidate_returns[k]))<1e-12)
            ds=[v for v in choices if v['case']==case and v['arm']==arm]
            selected_evidence=ev[f'{case}_{arm}_selected_indices']
            for b,name in enumerate(bookids):
                if name in ['equal8','strong8']:
                    selected=np.full(236,ids.index('base_'+name))
                else:
                    decs=[v for v in ds if v['book']==name]
                    check(f'{case}_{arm}_{name}_outer_count',len(decs)==15)
                    allowed=list(decs[0]['objectives']);selected=np.empty(236,int)
                    selected[:60]=ids.index(min(allowed))
                    for d in decs:
                        cut=d['cut']-84;stop=d['stop']-84
                        objective={key:math.fsum(math.log1p(float(v)) for v in candidate_returns[ids.index(key),cut-60:cut])/60 for key in allowed}
                        check(f'{case}_{arm}_{name}_objectives_{cut}',set(d['objectives'])==set(allowed) and max(abs(d['objectives'][k]-objective[k]) for k in allowed)<1e-12)
                        winner=min(k for k,v in objective.items() if v>=max(objective.values())-1e-12)
                        check(f'{case}_{arm}_{name}_choice_{cut}',winner==d['selected'] and d['train_end']==d['cut']-1 and d['train_start']==d['cut']-60)
                        selected[cut:stop]=ids.index(winner)
                    check(f'{case}_{arm}_{name}_selected_path',np.array_equal(selected_evidence[b-2],selected))
                expected=independent_path(configs,values,ranks,M[84:],selected,arm)[60:]
                error=float(np.max(abs(bw[b]-expected)));max_weight_error=max(max_weight_error,error)
                check(f'{case}_{arm}_{name}_continuous_weights',error<1e-7)
                r=np.asarray([math.fsum(float(w)*float(v) for w,v in zip(ww,rr) if np.isfinite(v)) for ww,rr in zip(bw[b],R[144:])])
                saved=monthly[(monthly['case']==case)&(monthly.arm==arm)&(monthly.book==name)].returns.to_numpy()
                check(f'{case}_{arm}_{name}_returns',np.max(abs(saved-r))<1e-12)
                stat=table[(table['case']==case)&(table.arm==arm)&(table.book==name)].iloc[0]
                wealth=math.prod(1+float(v) for v in r)
                check(f'{case}_{arm}_{name}_wealth',abs(stat.ending_wealth-wealth)<1e-10)
                check(f'{case}_{arm}_{name}_cagr',abs(stat.cagr_pct-100*(wealth**(12/176)-1))<1e-10)
    # Reconstruct all original references directly from frozen forecast parquets.
    ref=pd.read_csv(out/'original_references.csv');reference_returns={}
    raw=[]
    for draw in m.c.DRAWS:
        p=pd.read_parquet(m.c.FROZEN/f'predictions_{draw}.parquet').query("model=='nn_mse'")
        raw.append(p.pivot(index='date',columns='country',values='score').reindex(index=dates,columns=countries).to_numpy()[60:])
    raw=np.asarray(raw)
    for case,ix in m.CASES.items():
        s=raw[ix].mean(0)
        for arm in m.ARMS:
            for name in ['equal8','strong8']:
                w=independent_path([dict(family=name,param=0)],s[None],s[None],M[60:],np.zeros(260,int),arm)
                r=(w*np.nan_to_num(R[60:])).sum(-1)[84:]
                key=f'raw_{arm}_{name}';reference_returns[case,key]=r
                st=ref[(ref['case']==case)&(ref.book==key)].iloc[0]
                check('original_reference_'+case+'_'+key,abs(st.cagr_pct-100*np.expm1(12*np.log1p(r).mean()))<1e-10)
    # Independent bootstrap: represent resamples by month multiplicities.
    contrasts=pd.read_csv(out/'contrasts.csv');check('fifty_four_contrasts',len(contrasts)==54)
    look={};logs=[]
    for arm in m.ARMS:
        for name in ['equal8','strong8']+m.PRIMARY:
            look[arm,name]=len(logs)
            r=monthly[(monthly['case']=='pooled90')&(monthly.arm==arm)&(monthly.book==name)].returns.to_numpy();logs.append(np.log1p(r))
    for name in ['equal8','strong8']:
        look['original',name]=len(logs);logs.append(np.log1p(reference_returns['pooled90',f'raw_retained8_{name}']))
    rng=np.random.default_rng(20261019);starts=rng.integers(0,176,size=(10000,15))
    frequencies=np.zeros((10000,176))
    for j,row in enumerate(starts):frequencies[j]=np.bincount(np.concatenate([np.arange(s,s+12)%176 for s in row])[:176],minlength=176)
    logs=np.stack(logs,axis=-1)
    sampled=100*np.expm1(frequencies@logs*(12/176));actual=100*np.expm1(logs.mean(0)*12)
    boot=np.column_stack([sampled[:,look[row.arm,row.book]]-sampled[:,look[row.control_arm,row.control]] for row in contrasts.itertuples()])
    points=np.array([actual[look[row.arm,row.book]]-actual[look[row.control_arm,row.control]] for row in contrasts.itertuples()])
    sd=boot.std(0,ddof=1);z=np.divide(boot-points,sd,out=np.zeros_like(boot),where=sd>1e-12)
    q=float(np.quantile(np.max(abs(z),axis=1),.95))
    check('bootstrap_quantile',abs(q-summary['inference']['simultaneous_quantile'])<1e-10)
    for j,row in enumerate(contrasts.itertuples()):
        vals=[points[j],np.quantile(boot[:,j],.025),np.quantile(boot[:,j],.975),points[j]-q*sd[j],points[j]+q*sd[j]]
        check(f'bootstrap_{row.arm}_{row.book}_{row.control_arm}_{row.control}',np.max(abs(np.array(vals)-[row.cagr_gap_pp,row.ordinary_low,row.ordinary_high,row.simultaneous_low,row.simultaneous_high]))<1e-9)
    winners=[]
    for key in m.PRIMARY:
        rows=contrasts[(contrasts.arm=='fresh')&(contrasts.book==key)&(contrasts.control_arm=='fresh')]
        if (rows.simultaneous_low>0).all():winners.append(key)
    check('registered_gate',winners==summary['inference']['matched_passing_books'] and bool(winners)==summary['inference']['historical_matched_pass'])
    m.check()
    result=dict(status='passed',passed=len(tests),checks=tests,max_independent_weight_error=max_weight_error,
                methods='NaN-aware member normalization, SciPy calibration/softmax, threshold bisection, independent basket state machines, scalar compounding, bootstrap multiplicities',
                every_case_and_candidate_reconstructed=True,primary_and_secondary_choices_reconstructed=True)
    m.c.atomic(out/'numeric_validation.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='checks'},indent=2))


if __name__=='__main__':main()
