"""Synthetic contract tests and outcome-blind compute timing, before registration."""
import argparse
import json
import time
import numpy as np
import torch
import engine as e


def tests():
    rng=np.random.default_rng(9182)
    q=rng.normal(size=(60,34));mask=np.ones_like(q,bool);mask[:4,-2:]=False
    ss=np.tile([.001,.02,.4],(60,1))
    checked=0
    for cfg in e.CONFIGS:
        x=torch.tensor(q,requires_grad=True)
        w,held=e.portfolio(x,torch.tensor(mask),torch.tensor(ss),cfg,set())
        ref,rheld=e.numpy_portfolio(q,mask,ss,cfg,set())
        np.testing.assert_allclose(w.detach(),ref,rtol=0,atol=1e-12);checked+=1
        assert held==rheld and np.allclose(ref.sum(-1),1) and np.all(ref[~mask]==0);checked+=1
        rr=rng.normal(0,.03,q.shape)
        objective=torch.log1p((w*torch.tensor(rr)).sum(-1)).mean()
        objective.backward()
        direction=rng.normal(size=q.shape);eps=1e-6
        def f(a):
            v,_=e.numpy_portfolio(a,mask,ss,cfg,set())
            return np.log1p((v*rr).sum(-1)).mean()
        fd=(f(q+eps*direction)-f(q-eps*direction))/(2*eps)
        np.testing.assert_allclose((x.grad.numpy()*direction).sum(),fd,atol=1e-9,rtol=1e-4);checked+=1
    zero=np.tile([0.,0.,1.],(60,1))
    w,_=e.numpy_portfolio(q,mask,zero,e.CONFIGS[0],set())
    assert np.all((w>0).sum(-1)==8) and np.allclose(w[w>0],.125);checked+=1
    path,held=e.basket_path(np.tile(np.arange(34),(3,1)),np.ones((3,34),bool),set())
    assert set(np.flatnonzero(path[0]))==set(range(26,34));checked+=1
    s=np.arange(34,dtype=float);s[26]=20.5
    b,_=e.basket_path(s[None],np.ones((1,34),bool),held)
    assert b[0,26];checked+=1
    hist=rng.normal(size=(260,34));M=np.ones((320,34),bool);Y=rng.normal(0,.04,M.shape)
    for scale in ['cross','trailing']:
        base=e.history_state(hist,M,Y,144,scale)
        h2=hist.copy();y2=Y.copy();h2[84:]=1e6;y2[144:]=-1e6
        np.testing.assert_array_equal(base,e.history_state(h2,M,y2,144,scale));checked+=1
        altered=Y.copy();altered[143]+=10
        assert not np.array_equal(base,e.history_state(hist,M,altered,144,scale));checked+=1
    raw=rng.normal(size=(90,4,34))
    z=e.normalized(torch.tensor(raw),torch.ones((1,4,34),dtype=torch.bool))[0]
    z2=e.normalized(torch.tensor(raw*rng.uniform(.1,20,(90,1,1))+rng.normal(size=(90,1,1))),torch.ones((1,4,34),dtype=torch.bool))[0]
    np.testing.assert_allclose(z,z2,atol=1e-12);checked+=1
    net=e.Ensemble(243,list(range(90)));x=torch.randn(2,34,243)
    pooled=net.pooled(x,torch.ones((2,34),dtype=torch.bool))
    pooled.square().sum().backward()
    assert all(v.grad is not None and torch.isfinite(v.grad).all() for v in net.params.values());checked+=1
    # The joint objective reaches every member, rather than a selected 30-net block.
    assert all((v.grad.reshape(90,-1).abs().sum(-1)>0).all() for v in net.params.values() if v.shape[-1]!=1);checked+=1
    return checked


def benchmark(threads):
    torch.set_num_threads(threads)
    torch.manual_seed(99)
    net=e.Ensemble(243,list(range(90)))
    x=torch.randn(48,34,243);mask=torch.ones((48,34),dtype=torch.bool)
    states=torch.tensor(np.tile([.001,.02,.4],(48,1)))
    ret=torch.randn(48,34,dtype=torch.float64)*.04
    opt=torch.optim.AdamW(net.params.values(),lr=.00003,weight_decay=.01)
    times=[]
    for j in range(4):
        start=time.monotonic();q=net.pooled(x,mask)
        w,_=e.portfolio(q,mask,states,e.CONFIGS[0],set())
        loss=-100*torch.log1p((w*ret).sum(-1)).mean()
        opt.zero_grad();loss.backward();opt.step()
        times.append(time.monotonic()-start)
    return dict(threads=threads,full_90_forward_backward_seconds=times,
                median_seconds=float(np.median(times[1:])),mps_available=torch.backends.mps.is_available())


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--threads',type=int,default=1);p.add_argument('--tests',action='store_true')
    a=p.parse_args()
    if a.tests:
        torch.set_num_threads(1)
        n=tests();e.c.atomic(e.WORK/'preflight.json',dict(passed=n,failed=0));print(json.dumps(dict(passed=n)))
    else:
        result=benchmark(a.threads)
        e.c.atomic(e.WORK/f'benchmark_{a.threads}.json',result);print(json.dumps(result))
