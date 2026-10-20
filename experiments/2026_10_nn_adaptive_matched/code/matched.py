"""Corrected NN aggregation, matched execution and past-only selection.

Reads completed experiment caches and frozen snapshots only. Writes this
experiment's private scratch space. Version 1, 2026-10-19.
"""
import os
for _key in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:
    os.environ[_key]='1'
import fcntl
import hashlib
import importlib.util
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

ROOT=Path('/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO')
EXP=ROOT/'experiments/2026_10_nn_adaptive_matched'
CODE=EXP/'code'
WORK=ROOT/'Data/work/experiments/nn_adaptive_matched'
PARENT=ROOT/'Data/work/experiments/nn_adaptive_selection'
CANONICAL=ROOT/'Data/work/experiments/nn_cadence_weights'
_spec=importlib.util.spec_from_file_location('frozen_parent_contract',ROOT/'experiments/2026_10_nn_adaptive_selection/code/common.py')
c=importlib.util.module_from_spec(_spec); _spec.loader.exec_module(c)
START,EVAL,END=c.START,c.EVAL,c.END
CASES={'pooled90':[0,1,2],'draw0':[0],'draw1000':[1],'draw2000':[2],
       'without0':[1,2],'without1000':[0,2],'without2000':[0,1]}
ARMS=['fresh','retained8']
PRIMARY=[f'{s}_{f}' for s in ['s1','s2'] for f in c.FAMILIES]+['combined']


def timestamp():return datetime.now(ZoneInfo('America/Los_Angeles')).isoformat()


def snapshot():
    c.check_hashes()
    WORK.mkdir(parents=True,exist_ok=True)
    dst=WORK/'members.sqlite'
    if dst.exists():return
    output=sqlite3.connect(dst)
    try:
        output.execute('CREATE TABLE canonical(cut INT,draw INT,member INT,nrows INT,pred BLOB,meta TEXT,PRIMARY KEY(cut,draw,member))')
        output.execute('CREATE TABLE direct(cut INT,draw INT,member INT,nrows INT,scores BLOB,metadata TEXT,PRIMARY KEY(cut,draw,member))')
        for source,query,table in [(CANONICAL/'fits.sqlite',"SELECT cut,draw,member,nrows,pred,meta FROM fits WHERE mode='canonical' ORDER BY cut,draw,member",'canonical'),
                                   (PARENT/'fits.sqlite','SELECT cut,draw,member,nrows,scores,metadata FROM fits ORDER BY cut,draw,member','direct')]:
            db=sqlite3.connect(f'file:{source}?mode=ro',uri=True)
            try: rows=db.execute(query).fetchall()
            finally:db.close()
            assert len(rows)==(1980 if table=='canonical' else 1800)
            output.executemany(f'INSERT INTO {table} VALUES (?,?,?,?,?,?)',rows)
        output.commit()
    except Exception:
        output.close(); dst.unlink(); raise
    finally:
        output.close()


def check():
    c.check_hashes()
    m=json.loads((WORK/'manifest.json').read_text())
    assert c.digest(EXP/'PREREG.md')==m['prereg_sha256']
    assert c.digest(WORK/'members.sqlite')==m['members_sha256']
    for name,sha in m['code_hashes'].items():assert c.digest(CODE/name)==sha,name
    return m


def load_banks(data):
    """Normalize EACH member before averaging; keep all chronological metadata."""
    _,_,M,dates,countries,_=data
    canonical=np.zeros((3,260,34),float)
    direct=np.zeros((3,2,12,236,34),float)
    count_c=np.zeros((3,260),int);count_d=np.zeros((3,236),int)
    metadata=[]
    db=sqlite3.connect(f'file:{WORK}/members.sqlite?mode=ro',uri=True)
    try:
        for cut,draw,member,n,blob,meta in db.execute('SELECT * FROM canonical ORDER BY cut,draw,member'):
            assert cut in range(60,END,12) and draw in c.DRAWS and 0<=member<30 and n==min(12,END-cut)
            value=np.frombuffer(blob,np.float32).reshape(n,34).astype(float)
            z=c.standardize(value,M[cut:cut+n])[0]
            di=c.DRAWS.index(draw)
            canonical[di,cut-60:cut-60+n]+=z/30
            count_c[di,cut-60:cut-60+n]+=1
        for cut,draw,member,n,blob,meta in db.execute('SELECT * FROM direct ORDER BY cut,draw,member'):
            assert cut in c.CUTS and draw in c.DRAWS and 0<=member<30 and n==min(12,END-cut)
            value=np.frombuffer(blob,np.float32).reshape(2,12,n,34).astype(float)
            assert np.isfinite(value).all()
            z=c.standardize(value,np.broadcast_to(M[cut:cut+n],value.shape))[0]
            di=c.DRAWS.index(draw)
            direct[di,:,:,cut-START:cut-START+n]+=z/30
            count_d[di,cut-START:cut-START+n]+=1
            record=json.loads(meta);tr,va=c.split(cut,draw)
            assert record['seed']==c.seed(cut,draw,member)
            assert record['train_indices']==tr.tolist() and record['validation_indices']==va.tolist()
            assert record['prediction_start']==cut and record['prediction_stop']==cut+n
            assert len(record['candidates'])==12
            metadata.append(dict(cut=cut,draw=draw,member=member,**record))
    finally:db.close()
    assert np.all(count_c==30) and np.all(count_d==30)
    return canonical,direct,metadata


def stage1_inputs(scores,M,Y):
    cross,centered,sd=c.standardize(scores,M[60:])
    trailing=np.empty_like(cross);trailing[0]=cross[0]
    for i in range(1,len(cross)):
        trailing[i]=centered[i]/max(float(np.sqrt(np.mean(sd[max(0,i-60):i]**2))),1e-8)
    transforms={'cross':cross,'trailing':trailing}
    inputs=[]
    for cfg in c.STAGE1:
        u=transforms[cfg['scale']]
        if cfg['family']!='positive':inputs.append(u[24:]);continue
        fitted=[]
        for i in range(24,len(u)):
            lo=max(0,i-60);mm=M[60+lo:60+i]
            xx,yy=u[lo:i],Y[60+lo:60+i].astype(float)
            ow=mm/mm.sum(-1,keepdims=True);den=ow.sum()
            mx,my=(xx*ow).sum()/den,(yy*ow).sum()/den
            var=((xx-mx)**2*ow).sum()
            b=max(0.,float(((xx-mx)*(yy-my)*ow).sum()/max(var,1e-16)))
            fitted.append(my-b*mx+b*u[i])
        inputs.append(np.asarray(fitted))
    return inputs


def candidates(canonical,models,data):
    _,Y,M,_,_,_=data
    configs=[dict(cfg) for cfg in c.STAGE1]
    inputs=stage1_inputs(canonical,M,Y)
    ranks=[canonical[24:]]*42
    for kind,prefix in enumerate(['mse','s2']):
        for k,cfg in enumerate(c.STAGE2):
            configs.append(dict(cfg,id=prefix+'_'+cfg['id']))
            inputs.append(c.standardize(models[kind,k],M[START:])[0])
            ranks.append(models[kind,k])
    for name in ['equal8','strong8']:
        configs.append(dict(id='base_'+name,family=name,param=0))
        inputs.append(canonical[24:]);ranks.append(canonical[24:])
    return configs,np.asarray(inputs),np.asarray(ranks)


def step(cfg,values,scores,mask,held,arm):
    order=np.flatnonzero(mask)
    order=order[np.argsort(-scores[order],kind='stable')]
    if arm=='retained8' or cfg['family'] in ['equal8','strong8']:
        if arm=='retained8':
            keep=[int(i) for i in order[:16] if i in held]
            fill=[int(i) for i in order if i not in held][:8-len(keep)]
            held=set(keep+fill)
            choose=[int(i) for i in order if i in held]
        else:choose=order[:8].tolist();held=set(choose)
        assert len(choose)==8
        admissible=np.zeros_like(mask);admissible[choose]=True
    else:admissible=mask;choose=order.tolist();held=set()
    if cfg['family'] in ['equal8','strong8']:
        out=np.zeros_like(values)
        w=np.arange(8,0,-1,dtype=float) if cfg['family']=='strong8' else np.ones(8)
        out[choose]=w/w.sum()
    else:out=c.allocate(values[None],admissible[None],cfg['family'],cfg['param'])[0]
    return out,held


def candidate_paths(configs,values,ranks,M,arm):
    out=np.empty_like(values)
    for k,cfg in enumerate(configs):
        held=set()
        for t in range(len(M)):
            out[k,t],held=step(cfg,values[k,t],ranks[k,t],M[t],held,arm)
    return out


def groups(configs):
    ids=[v['id'] for v in configs]
    out={f'{prefix}_{family}':[i for i,cfg in enumerate(configs)
                              if cfg['id'].startswith(prefix+'_') and cfg['family']==family]
         for prefix in ['s1','mse','s2'] for family in c.FAMILIES}
    s1=list(range(42));s2=list(range(54,66))
    out.update(s1_overall=s1,s2_overall=s2,combined=s1+s2+[66,67],challenger_only=s1+s2)
    assert len(out)==16 and len(ids)==68
    return out


def choose_paths(configs,values,ranks,candidate_w,M,R,arm):
    """Each selector owns one continuous basket, including annual switches."""
    ids=[v['id'] for v in configs]
    candidate_r=(candidate_w*np.nan_to_num(R)[None]).sum(-1)
    assert np.isfinite(candidate_r).all() and np.all(candidate_r>-1)
    books={'equal8':candidate_w[66,60:],'strong8':candidate_w[67,60:]}
    decisions=[];chosen_indices=[]
    for name,indexes in groups(configs).items():
        chosen=np.empty(len(M),int)
        chosen[:60]=min(indexes,key=lambda k:ids[k])
        for cut in range(60,len(M),12):
            objective=np.log1p(candidate_r[indexes,cut-60:cut]).mean(-1)
            near=[indexes[j] for j in np.flatnonzero(objective>=objective.max()-1e-12)]
            best=min(near,key=lambda k:ids[k]);end=min(cut+12,len(M))
            chosen[cut:end]=best
            decisions.append(dict(book=name,cut=cut+START,stop=end+START,
                                  train_start=cut+START-60,train_end=cut+START-1,
                                  selected=ids[best],objectives={ids[k]:float(v) for k,v in zip(indexes,objective)}))
        path=np.empty((len(M),34));held=set()
        for t,k in enumerate(chosen):path[t],held=step(configs[k],values[k,t],ranks[k,t],M[t],held,arm)
        books[name]=path[60:];chosen_indices.append(chosen)
    return books,decisions,np.asarray(chosen_indices)


def metrics(r,w):
    log=np.log1p(r);wealth=float(np.exp(log.sum()))
    return dict(cagr_pct=float(100*np.expm1(log.mean()*12)),total_return_pct=100*(wealth-1),
                ending_wealth=wealth,mean_held=float((w>1e-12).sum(-1).mean()),
                effective_held=float(np.mean(1/(w*w).sum(-1))),max_weight_pct=float(w.max()*100))


def progress(stage,**extra):
    c.atomic(WORK/'progress.json',dict(status='running',stage=stage,updated_at=timestamp(),
                                     inherited_member_jobs=1800,inherited_training_phases=23400,
                                     new_training_phases=0,**extra))


def references(data):
    _,_,M,dates,countries,R=data
    banks=c.control_scores(dates,countries)
    rows=[];paths={}
    for case,ix in CASES.items():
        scores=banks[ix].mean(0)[60:]
        for arm in ARMS:
            for name in ['equal8','strong8']:
                cfg=dict(family=name,param=0)
                held=set();weights=[]
                for t in range(260):
                    w,held=step(cfg,scores[t],scores[t],M[t+60],held,arm);weights.append(w)
                weights=np.asarray(weights);r=(weights*np.nan_to_num(R[60:])).sum(-1)
                key=f'raw_{arm}_{name}'
                paths[case,key]=r[84:]
                rows.append(dict(case=case,book=key,**metrics(r[84:],weights[84:])))
    return pd.DataFrame(rows),paths


def inference(all_returns,reference):
    """One simultaneous family covers every declared 54 CAGR comparison."""
    names=[];series=[];lookup={}
    for arm in ARMS:
        for name in ['equal8','strong8']+PRIMARY:
            lookup[arm,name]=len(series);names.append((arm,name));series.append(all_returns[arm][name])
    for name in ['equal8','strong8']:
        lookup['original',name]=len(series);names.append(('original',name));series.append(reference['pooled90',f'raw_retained8_{name}'])
    r=np.stack(series,axis=-1);n=len(r)
    rng=np.random.default_rng(20261019)
    starts=rng.integers(0,n,size=(10000,int(np.ceil(n/12))))
    ix=((starts[:,:,None]+np.arange(12))%n).reshape(10000,-1)[:,:n]
    log=np.log1p(r)
    boot=100*np.expm1(12*log[ix].mean(1));actual=100*np.expm1(12*log.mean(0))
    pairs=[]
    for arm,control_arm in [('fresh','fresh'),('retained8','retained8'),('fresh','original')]:
        for name in PRIMARY:
            for control in ['equal8','strong8']:
                pairs.append((arm,name,control_arm,control,lookup[arm,name],lookup[control_arm,control]))
    differences=np.column_stack([boot[:,a]-boot[:,b] for *_,a,b in pairs])
    points=np.array([actual[a]-actual[b] for *_,a,b in pairs])
    sd=differences.std(0,ddof=1)
    z=np.divide(differences-points,sd,out=np.zeros_like(differences),where=sd>1e-12)
    q=float(np.quantile(np.max(abs(z),axis=1),.95))
    rows=[dict(arm=arm,book=name,control_arm=ca,control=co,cagr_gap_pp=float(points[j]),
               ordinary_low=float(np.quantile(differences[:,j],.025)),ordinary_high=float(np.quantile(differences[:,j],.975)),
               simultaneous_low=float(points[j]-q*sd[j]),simultaneous_high=float(points[j]+q*sd[j]))
          for j,(arm,name,ca,co,_,_) in enumerate(pairs)]
    frame=pd.DataFrame(rows)
    passing=[];upgrades=[]
    for name in PRIMARY:
        matched=frame[(frame.arm=='fresh')&(frame.book==name)&(frame.control_arm=='fresh')]
        original=frame[(frame.arm=='fresh')&(frame.book==name)&(frame.control_arm=='original')]
        if (matched.simultaneous_low>0).all():passing.append(name)
        if (matched.simultaneous_low>0).all() and (original.simultaneous_low>0).all():upgrades.append(name)
    return frame,dict(replicates=10000,block_months=12,seed=20261019,comparisons=54,simultaneous_quantile=q,
                      historical_matched_pass=bool(passing),matched_passing_books=passing,
                      historical_original_upgrade=bool(upgrades),original_upgrade_books=upgrades)


def run():
    manifest=check()
    lock=(WORK/'runner.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if (WORK/'STOP_REQUESTED').exists():raise RuntimeError('STOP_REQUESTED')
    now=datetime.now(ZoneInfo('America/Los_Angeles'))
    assert not 360<=now.hour*60+now.minute<510,'Quiet window: do not launch analysis.'
    data=c.arrays();_,Y,M,dates,countries,R=data
    progress('normalizing_cached_members')
    canonical,models,meta=load_banks(data)
    out=WORK/'results';out.mkdir(exist_ok=True)
    evidence=dict(realized=R[START:],eligible=M[START:],dates=dates[EVAL:].astype(str).to_numpy(dtype=str),countries=np.array(countries))
    summaries=[];monthly=[];candidate_months=[];decisions=[];era=[];pooled={}
    for ci,(case,ix) in enumerate(CASES.items()):
        configs,values,ranks=candidates(canonical[ix].mean(0),models[ix].mean(0),data)
        ids=[v['id'] for v in configs]
        for ai,arm in enumerate(ARMS):
            if (WORK/'STOP_REQUESTED').exists():raise RuntimeError('STOP_REQUESTED')
            progress('portfolio_replay',case=case,arm=arm,completed_case_arms=ci*2+ai,total_case_arms=14)
            cw=candidate_paths(configs,values,ranks,M[START:],arm)
            books,ds,selected=choose_paths(configs,values,ranks,cw,M[START:],R[START:],arm)
            decisions.extend(dict(case=case,arm=arm,**v) for v in ds)
            cr=(cw*np.nan_to_num(R[START:])[None]).sum(-1)
            for j,name in enumerate(ids):
                candidate_months.extend(dict(case=case,arm=arm,candidate=name,date=str(date.date()),returns=float(v)) for date,v in zip(dates[START:],cr[j]))
            for name,w in books.items():
                r=(w*np.nan_to_num(R[EVAL:])).sum(-1)
                summaries.append(dict(case=case,arm=arm,book=name,**metrics(r,w)))
                monthly.extend(dict(case=case,arm=arm,book=name,date=str(date.date()),returns=float(v)) for date,v in zip(dates[EVAL:],r))
                periods={'first88':np.arange(88),'last88':np.arange(88,176),'2020plus':np.flatnonzero(dates[EVAL:].year>=2020)}
                periods.update({str(y):np.flatnonzero(dates[EVAL:].year==y) for y in sorted(set(dates[EVAL:].year))})
                for period,ti in periods.items():era.append(dict(case=case,arm=arm,book=name,period=period,months=len(ti),**metrics(r[ti],w[ti])))
            evidence[f'{case}_{arm}_candidate_weights']=cw
            evidence[f'{case}_{arm}_book_weights']=np.asarray(list(books.values()))
            evidence[f'{case}_{arm}_selected_indices']=selected
            if case=='pooled90':pooled[arm]={name:(w*np.nan_to_num(R[EVAL:])).sum(-1) for name,w in books.items()}
    ref,refpaths=references(data)
    contrasts,info=inference(pooled,refpaths)
    frame=pd.DataFrame(summaries)
    for control in ['equal8','strong8']:
        baselines=frame[frame.book==control].set_index(['case','arm']).cagr_pct
        frame['gap_vs_'+control+'_pp']=[row.cagr_pct-baselines.loc[row['case'],row.arm] for _,row in frame.iterrows()]
    frame.to_csv(out/'portfolio_summary.csv',index=False)
    pd.DataFrame(monthly).to_csv(out/'monthly.csv',index=False)
    pd.DataFrame(candidate_months).to_csv(out/'candidate_monthly.csv',index=False)
    pd.DataFrame(era).to_csv(out/'era_returns.csv',index=False)
    ref.to_csv(out/'original_references.csv',index=False)
    contrasts.to_csv(out/'contrasts.csv',index=False)
    c.atomic(out/'choices.json',decisions)
    c.atomic(out/'fit_accounting.json',meta)
    evidence['candidate_ids']=np.array(ids);evidence['book_ids']=np.array(list(books))
    np.savez_compressed(out/'weights.npz',**evidence)
    np.savez_compressed(out/'normalized_scores.npz',canonical=canonical,models=models)
    summary=dict(experiment_id=manifest['experiment_id'],parent_id='M_20261019_002',status='awaiting_validation',
                 generated_at=timestamp(),start=str(dates[EVAL].date()),end=str(dates[-1].date()),months=176,
                 arms=ARMS,books_per_arm=18,candidates=68,cases=7,
                 reused_direct_member_jobs=1800,reused_training_phases=23400,reused_canonical_member_jobs=1980,
                 new_training_phases=0,ensemble='Standardize each member before averaging; same recipe for every model',
                 inference=info,production_changed=False,pooled=frame[frame['case']=='pooled90'].to_dict('records'))
    c.atomic(out/'summary.json',summary)
    c.atomic(WORK/'progress.json',dict(status='awaiting_validation',stage='independent_audit',updated_at=timestamp(),completed_case_arms=14,total_case_arms=14))
    print(frame[frame['case']=='pooled90'].to_string(index=False))
    return summary
