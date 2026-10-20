"""Gate-one checks, independent toy state machine and future-label poisoning."""
import json
import sqlite3
import numpy as np
import pandas as pd
import matched as m


def main():
    m.snapshot();c=m.c
    data=c.arrays();_,Y,M,dates,countries,R=data
    tests=[]
    def check(name,ok):
        if not bool(ok):raise AssertionError(name)
        tests.append(name)
    rng=np.random.default_rng(20261019)
    scores=rng.normal(size=(90,30,34));mask=rng.random((30,34))>.12
    changed=scores.copy()
    factors=rng.uniform(.25,100,(90,30,1));offsets=rng.normal(size=(90,30,1))*3
    changed=changed*factors+offsets
    before=c.standardize(scores,np.broadcast_to(mask,scores.shape))[0].mean(0)
    after=c.standardize(changed,np.broadcast_to(mask,scores.shape))[0].mean(0)
    check('member_affine_invariance',np.max(abs(before-after))<1e-12)
    for cfg in c.STAGE2:
        a=c.allocate(c.standardize(before,mask)[0],mask,cfg['family'],cfg['param'])
        b=c.allocate(c.standardize(after,mask)[0],mask,cfg['family'],cfg['param'])
        check('allocation_affine_invariance_'+cfg['id'],np.max(abs(a-b))<1e-11)
    # Both controls and every allocation family share exactly the same basket operator.
    s=rng.normal(size=(40,34));eligible=np.ones_like(s,dtype=bool)
    held=set();expected=[]
    for row in s:
        order=np.argsort(-row,kind='stable').tolist()
        retained=sorted(held.intersection(order[:16]),key=order.index)
        entrants=[j for j in order if j not in held][:8-len(retained)]
        held=set(retained+entrants);expected.append(held.copy())
    for family in ['equal8','strong8']+c.FAMILIES:
        cfg=dict(family=family,param=1 if family!='positive' else 0)
        held=set()
        for t in range(len(s)):
            z=c.standardize(s[t:t+1],eligible[t:t+1])[0][0]
            w,held=m.step(cfg,z,s[t],eligible[t],held,'retained8')
            check(f'common_retention_{family}_{t}',held==expected[t] and abs(w.sum()-1)<1e-12 and
                  np.max(abs(w[[j for j in range(34) if j not in held]]))<1e-12)
    for strong in [False,True]:
        old=c.control_weights(s,eligible,strong)
        cfg=dict(family='strong8' if strong else 'equal8',param=0);held=set();new=[]
        for t in range(len(s)):
            w,held=m.step(cfg,s[t],s[t],eligible[t],held,'retained8');new.append(w)
        check('parent_basket_equivalence_'+str(strong),np.array_equal(old,np.asarray(new)))
    canonical,models,metadata=m.load_banks(data)
    check('complete_direct_metadata',len(metadata)==1800)
    check('canonical_shape',canonical.shape==(3,260,34) and np.isfinite(canonical).all())
    check('direct_shape',models.shape==(3,2,12,236,34) and np.isfinite(models).all())
    # Rebuild two real member pools with an explicit per-row calculation.
    db=sqlite3.connect(f'file:{m.WORK}/members.sqlite?mode=ro',uri=True)
    try:
        for cut in [84,204,312]:
            rows=db.execute('SELECT nrows,scores FROM direct WHERE cut=? AND draw=0 ORDER BY member',(cut,)).fetchall()
            n=rows[0][0];bank=np.stack([np.frombuffer(blob,np.float32).reshape(2,12,n,34).astype(float) for _,blob in rows])
            for kind in range(2):
                for k in range(12):
                    z=[]
                    for member in bank[:,kind,k]:
                        output=np.zeros_like(member)
                        for t,row in enumerate(member):
                            valid=M[cut+t];v=row[valid]
                            output[t,valid]=(v-v.mean())/max(v.std(ddof=0),1e-8)
                        z.append(output)
                    reference=np.asarray(z).mean(0)
                    check(f'real_normalized_pool_{cut}_{kind}_{k}',np.max(abs(reference-models[0,kind,k,cut-m.START:cut-m.START+n]))<1e-12)
    finally:db.close()
    # Known original results must still replay before corrected outcomes are seen.
    original=c.control_scores(dates,countries).mean(0)
    archive=pd.read_csv(c.FROZEN/'control_monthly.csv')
    for name,strong in [('equal8',False),('steep8',True)]:
        w=c.control_weights(original[60:],M[60:],strong)
        ret=(w*np.nan_to_num(R[60:])).sum(-1)
        ref=archive[archive.book=='canonical_12m/'+name].returns.to_numpy()
        check('original_260_replay_'+name,np.max(abs(ret-ref))<1e-12)
    cfg,values,ranks=m.candidates(canonical.mean(0),models.mean(0),data)
    poisoned=Y.copy();poisoned[204:]=rng.normal(size=poisoned[204:].shape)
    poisoned_data=list(data);poisoned_data[1]=poisoned
    _,altered,_=m.candidates(canonical.mean(0),models.mean(0),poisoned_data)
    check('calibration_future_poison',np.array_equal(values[:42,:121],altered[:42,:121]))
    for arm in m.ARMS:
        cw=m.candidate_paths(cfg,values,ranks,M[m.START:],arm)
        a,ds,chosen=m.choose_paths(cfg,values,ranks,cw,M[m.START:],R[m.START:],arm)
        altered_r=R[m.START:].copy();altered_r[120:]=2
        b,dsp,chosensp=m.choose_paths(cfg,values,ranks,cw,M[m.START:],altered_r,arm)
        for name in a:
            check('selection_future_poison_'+arm+'_'+name,np.array_equal(a[name][:72],b[name][:72]))
        check('continuous_selector_state_'+arm,chosen.shape==(16,236))
        check('incumbents_eligible_'+arm,all(set(['base_equal8','base_strong8']).issubset(d['objectives']) for d in ds if d['book']=='combined'))
    result=dict(status='passed',passed=len(tests),checks=tests,new_training_phases=0,
                inherited_training_phases=23400,complete_direct_members=1800,complete_canonical_members=1980)
    c.atomic(m.WORK/'preflight.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='checks'},indent=2))


if __name__=='__main__':main()
