"""Full-ensemble training and the exact calibrated/retained decision operator."""
import os
for key in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
    os.environ[key] = '1'
import copy
import importlib.util
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import torch

ROOT = Path('/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO')
EXP = ROOT/'experiments/2026_10_nn_joint_edge'
WORK = ROOT/'Data/work/experiments/nn_joint_edge'
spec = importlib.util.spec_from_file_location('matched_contract', ROOT/'experiments/2026_10_nn_adaptive_matched/code/matched.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
c = m.c
CONFIGS = [dict(id=f'{s}_h{h:g}', scale=s, hurdle=h)
           for s in ['cross', 'trailing'] for h in [0., .0025, .005]]
CUTS = list(range(144, 320, 12))


def pause():
    while True:
        if (WORK/'STOP_REQUESTED').exists():
            raise InterruptedError('STOP_REQUESTED; no automatic restart')
        now = datetime.now(ZoneInfo('America/Los_Angeles'))
        if not 360 <= now.hour*60+now.minute < 510:
            return
        time.sleep(15)


def normalized(x, mask):
    x = x.double()
    n = mask.sum(-1, keepdim=True)
    center = torch.where(mask, x, 0.).sum(-1, keepdim=True)/n
    centered = torch.where(mask, x-center, 0.)
    sd = ((centered.square().sum(-1, keepdim=True)/n).clamp_min(1e-16)).sqrt()
    return centered/sd, centered, sd


def history_state(q, mask, labels, t, scale):
    """Only q/labels at indices <t are read. q starts at global month 60."""
    assert 84 <= t <= len(mask)
    i = t-60
    assert len(q) >= i and np.isfinite(q[:i]).all()
    z, centered, sd = c.standardize(q[:i], mask[60:t])
    if scale == 'cross':
        u = z
    else:
        u = np.empty_like(z); u[0] = z[0]
        for j in range(1, i):
            u[j] = centered[j]/max(float(np.sqrt(np.mean(sd[max(0,j-60):j]**2))), 1e-8)
    lo = max(0, i-60)
    mm = mask[60+lo:t]
    xx, yy = u[lo:i], labels[60+lo:t].astype(float)
    ow = mm/mm.sum(-1, keepdims=True)
    mx, my = (xx*ow).sum()/ow.sum(), (yy*ow).sum()/ow.sum()
    b = max(0., float(((xx-mx)*(yy-my)*ow).sum()/max(((xx-mx)**2*ow).sum(), 1e-16)))
    denom = max(float(np.sqrt(np.mean(sd[max(0,i-60):i]**2))), 1e-8)
    return np.array([my-b*mx, b, denom], float)


def basket_path(scores, mask, held):
    """Hard, stable basket operator; no surrogate derivative through ranks."""
    out = np.zeros_like(mask, bool)
    held = set(held)
    for t, (s, mm) in enumerate(zip(scores, mask)):
        order = np.flatnonzero(mm)
        order = order[np.argsort(-s[order], kind='stable')]
        keep = [int(j) for j in order[:16] if j in held]
        fill = [int(j) for j in order if j not in held][:8-len(keep)]
        held = set(keep+fill)
        assert len(held) == 8
        out[t, list(held)] = True
    return out, held


def portfolio(q, mask, states, cfg, held):
    z, centered, _ = normalized(q, mask)
    u = z if cfg['scale'] == 'cross' else centered/states[:, 2:3]
    edges = (states[:, :1]+states[:, 1:2]*u-cfg['hurdle']).clamp_min(0)
    basket, final = basket_path(q.detach().cpu().numpy(), mask.cpu().numpy(), held)
    bm = torch.as_tensor(basket, device=q.device)
    edges = torch.where(bm, edges, 0.)
    total = edges.sum(-1, keepdim=True)
    weights = torch.where(total > 0, edges/total.clamp_min(1e-16), bm.double()/8)
    return weights, final


def numpy_portfolio(q, mask, states, cfg, held):
    basket, final = basket_path(q, mask, held)
    z, centered, _ = c.standardize(q, mask)
    u = z if cfg['scale'] == 'cross' else centered/states[:, 2:3]
    edge = np.where(basket, np.maximum(states[:, :1]+states[:, 1:2]*u-cfg['hurdle'], 0), 0)
    total = edge.sum(-1, keepdims=True)
    return np.divide(edge, total, out=basket.astype(float)/8, where=total > 0), final


class Ensemble:
    def __init__(self, features, seeds):
        models = []
        for seed in seeds:
            torch.manual_seed(seed)
            models.append(torch.nn.Sequential(torch.nn.Linear(features, 256), torch.nn.GELU(),
                          torch.nn.Dropout(.15), torch.nn.Linear(256, 128), torch.nn.GELU(),
                          torch.nn.Dropout(.15), torch.nn.Linear(128, 1)))
        self.base = copy.deepcopy(models[0]).to('meta')
        self.params, self.buffers = torch.func.stack_module_state(models)
        self.n = len(seeds)

    def forward(self, x, training=False):
        self.base.train(training)
        def call(p, b):
            return torch.func.functional_call(self.base, (p, b), (x,)).squeeze(-1)
        return torch.vmap(call, in_dims=(0,0), randomness='different')(self.params, self.buffers)

    def pooled(self, x, mask):
        return normalized(self.forward(x), mask[None])[0].mean(0)

    def state(self):
        return {k:v.detach().clone() for k,v in self.params.items()}

    def restore(self, state):
        with torch.no_grad():
            for k,v in state.items(): self.params[k].copy_(v)


def fit(data, histories, held_before, cut, repetition, event, mse_cap=120, fine_cap=60, live=True):
    """Labels outside the historical [cut-60,cut) interval never enter fitting."""
    X, Y, M, _, _, R = data
    start = cut-60
    # Explicit copies prevent downstream code from reading any outer targets.
    x = torch.from_numpy(X[start:cut].copy())
    y = torch.from_numpy(Y[start:cut].copy())
    mask = torch.from_numpy(M[start:cut].copy())
    ret = torch.tensor(np.nan_to_num(R[start:cut]), dtype=torch.float64)
    states = {book:{scale:torch.tensor(np.stack([history_state(histories[book], M, Y, t, scale)
              for t in range(start,cut)])) for scale in ['cross','trailing']}
              for book in ['joint','mse']}
    seeds = [20261019+repetition*1000000+CUTS.index(cut)*10000+j for j in range(90)]
    net = Ensemble(X.shape[-1], seeds)
    opt = torch.optim.AdamW(net.params.values(), lr=.001, weight_decay=.01)
    best, best_epoch, best_state = float('inf'), 0, None
    mse_trace = []
    for epoch in range(1,mse_cap+1):
        if live: pause()
        pred = net.forward(x[:48], training=True)
        loss = (((pred-y[:48])**2*mask[:48]).sum(-1)/mask[:48].sum(-1)).mean(-1).sum()
        if not torch.isfinite(loss): raise ValueError('nonfinite warm-up')
        opt.zero_grad(); loss.backward()
        torch.nn.utils.clip_grad_norm_(net.params.values(),5,error_if_nonfinite=True); opt.step()
        with torch.no_grad():
            pv = net.forward(x[48:])
            value = float((((pv-y[48:])**2*mask[48:]).sum(-1)/mask[48:].sum(-1)).mean())
        mse_trace.append(value)
        if value < best-1e-9:
            best, best_epoch, best_state = value,epoch,net.state()
        event(stage='mse',epoch=epoch,config=None)
        if epoch-best_epoch >= 20: break
    net.restore(best_state)
    warm = net.state()
    with torch.no_grad():
        warmq = net.pooled(x,mask)
        warmout = net.pooled(torch.from_numpy(X[cut:min(cut+12,len(X))].copy()),
                             torch.from_numpy(M[cut:min(cut+12,len(X))].copy())).numpy()
    out = {'mse_q':warmq.numpy(), 'mse_out':warmout}
    records=[]; selected_state=None
    best_candidate = -float('inf'); chosen_id = None
    xp = torch.from_numpy(X[cut:min(cut+12,len(X))].copy())
    mp = torch.from_numpy(M[cut:min(cut+12,len(X))].copy())
    for cfg in CONFIGS:
        net.restore(warm)
        ss=states['joint'][cfg['scale']]
        with torch.no_grad():
            w,_=portfolio(warmq,mask,ss,cfg,held_before['joint'])
            initial=float(torch.log1p((w[48:]*ret[48:]).sum(-1)).mean())
        best, chosen_epoch, state = initial,0,warm
        opt=torch.optim.AdamW(net.params.values(),lr=.00003,weight_decay=.01)
        trace=[]
        for epoch in range(1,fine_cap+1):
            if live: pause()
            q=net.pooled(x[:48],mask[:48])
            w,_=portfolio(q,mask[:48],ss[:48],cfg,held_before['joint'])
            loss=-100*torch.log1p((w*ret[:48]).sum(-1)).mean()
            if not torch.isfinite(loss): raise ValueError('nonfinite portfolio loss')
            opt.zero_grad();loss.backward()
            torch.nn.utils.clip_grad_norm_(net.params.values(),5,error_if_nonfinite=True);opt.step()
            with torch.no_grad():
                q=net.pooled(x,mask)
                w,_=portfolio(q,mask,ss,cfg,held_before['joint'])
                value=float(torch.log1p((w[48:]*ret[48:]).sum(-1)).mean())
            trace.append(dict(epoch=epoch,train_log_growth=-float(loss.detach())/100,
                              validation_log_growth=value))
            if value > best+1e-7: best,chosen_epoch,state=value,epoch,net.state()
            event(stage='joint',epoch=epoch,config=cfg['id'])
            if epoch-chosen_epoch>=12: break
        net.restore(state)
        with torch.no_grad():
            q=net.pooled(x,mask).numpy(); qp=net.pooled(xp,mp).numpy()
        out[cfg['id']+'_q']=q;out[cfg['id']+'_out']=qp
        with torch.no_grad():
            w,_=portfolio(warmq,mask,states['mse'][cfg['scale']],cfg,held_before['mse'])
            mv=float(torch.log1p((w[48:]*ret[48:]).sum(-1)).mean())
        records.append(dict(config=cfg['id'],initial_validation=initial,
                            validation=best,selected_epoch=chosen_epoch,
                            epochs=epoch,trace=trace,mse_validation=mv))
        if best>best_candidate+1e-12 or (abs(best-best_candidate)<=1e-12 and cfg['id']<chosen_id):
            best_candidate,chosen_id,selected_state=best,cfg['id'],net.state()
    mvmax=max(r['mse_validation'] for r in records)
    mse_chosen=min(r['config'] for r in records if r['mse_validation']>=mvmax-1e-12)
    return out,dict(cut=cut,repetition=repetition,seeds=seeds,training=list(range(start,cut-12)),
                    validation=list(range(cut-12,cut)),mse_epochs=len(mse_trace),
                    mse_selected_epoch=best_epoch,mse_trace=mse_trace,
                    joint_selected=chosen_id,mse_selected=mse_chosen,candidates=records),selected_state
