"""Shared MSE checkpoint controls and allocation-aligned log-growth fine-tuning.

Only job-local prior training/validation tensors enter losses. Prediction-period
returns are never supplied to training. CPU single-threaded, deterministic seeds.
"""
import os
for _key in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
    os.environ[_key] = '1'

import time
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import torch
import common as c

DATA = None


def quiet_pause(job):
    if 'test_mse_epochs' in job:
        return
    while True:
        now = datetime.now(ZoneInfo('America/Los_Angeles'))
        if not 360 <= now.hour*60+now.minute < 510:
            return
        time.sleep(30)


class Entmax15(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x):
        v = (x - x.max(dim=-1, keepdim=True).values) / 2
        u = v.sort(dim=-1, descending=True).values
        rho = torch.arange(1, x.shape[-1]+1, dtype=x.dtype, device=x.device)
        mean = u.cumsum(-1) / rho
        mean2 = (u*u).cumsum(-1) / rho
        delta = (1 - rho * (mean2 - mean*mean)) / rho
        taus = mean - torch.sqrt(torch.clamp(delta, min=0))
        k = (taus <= u).sum(-1, keepdim=True).clamp_min(1)
        tau = taus.gather(-1, k-1)
        p = torch.clamp(v-tau, min=0)**2
        ctx.save_for_backward(p)
        return p

    @staticmethod
    def backward(ctx, grad):
        (p,) = ctx.saved_tensors
        root = p.sqrt()
        q = (grad*root).sum(-1, keepdim=True) / root.sum(-1, keepdim=True)
        return root * (grad-q)


def weights(scores, mask, cfg):
    n = mask.sum(-1, keepdim=True)
    s = torch.where(mask, scores, 0.)
    mu = s.sum(-1, keepdim=True) / n
    centered = torch.where(mask, s-mu, 0.)
    sd = torch.sqrt(((centered**2).sum(-1, keepdim=True) / n).clamp_min(1e-16))
    z = centered / sd
    family, param = cfg['family'], cfg['param']
    if family == 'positive':
        p = torch.where(mask, (z-param).clamp_min(0), 0.)
        total = p.sum(-1, keepdim=True)
        return torch.where(total > 0, p/total.clamp_min(1e-16), mask.to(s.dtype)/n)
    # A finite sentinel avoids inf arithmetic in sorted entmax threshold sums.
    x = torch.where(mask, z/param, -10000.)
    if family == 'softmax':
        p = x.softmax(-1)
    elif family == 'entmax':
        p = Entmax15.apply(x)
    elif family == 'sparsemax':
        v = x - x.max(-1, keepdim=True).values
        u = v.sort(-1, descending=True).values
        rho = torch.arange(1, x.shape[-1]+1, device=x.device, dtype=x.dtype)
        sums = u.cumsum(-1)
        k = (1 + rho*u > sums).sum(-1, keepdim=True).clamp_min(1)
        tau = (sums.gather(-1, k-1)-1)/k
        p = (v-tau).clamp_min(0)
    else:
        raise ValueError(family)
    return torch.where(mask, p, 0.)


def initialize(data):
    global DATA
    torch.set_num_threads(1)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass
    DATA = data


def model(n):
    return torch.nn.Sequential(torch.nn.Linear(n, 256), torch.nn.GELU(), torch.nn.Dropout(.15),
                               torch.nn.Linear(256, 128), torch.nn.GELU(), torch.nn.Dropout(.15),
                               torch.nn.Linear(128, 1))


def state(net):
    return {k: v.detach().clone() for k, v in net.state_dict().items()}


def growth(scores, m, r, cfg):
    ret = (weights(scores, m, cfg) * r).sum(-1)
    return torch.log1p(ret).mean()


def fit(job):
    """One member job contains one MSE trajectory and twelve fine-tunes."""
    cut, draw, member = job['cut'], job['draw'], job['member']
    seed = c.seed(cut, draw, member)
    tr, va = c.split(cut, draw)
    X, Y, M, _, _, R = DATA
    stop = min(cut+12, len(X))
    begun = time.monotonic()
    # Deliberately copy ONLY historical labels, making the target boundary explicit.
    xt = torch.from_numpy(X[tr].copy()); xv = torch.from_numpy(X[va].copy())
    yt = torch.from_numpy(Y[tr].copy())
    mt = torch.from_numpy(M[tr].copy()); mv = torch.from_numpy(M[va].copy())
    rt = torch.tensor(np.nan_to_num(R[tr]), dtype=torch.float32)
    rv = torch.tensor(np.nan_to_num(R[va]), dtype=torch.float32)
    xp = torch.from_numpy(X[cut:stop].copy())
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    net = model(X.shape[-1])
    opt = torch.optim.AdamW(net.parameters(), lr=.001, weight_decay=.01)
    best = np.full(12, -np.inf)
    best_states = [None]*12
    best_epochs = np.zeros(12, int)
    mse_max = job.get('test_mse_epochs', 300)
    direct_max = job.get('test_direct_epochs', 150)
    for epoch in range(1, mse_max+1):
        quiet_pause(job)
        net.train()
        order = rng.permutation(len(tr))
        for offset in range(0, len(tr), 32):
            ix = order[offset:offset+32]
            pred = net(xt[ix]).squeeze(-1)
            loss = ((((pred-yt[ix])**2)*mt[ix]).sum(-1)/mt[ix].sum(-1)).mean()
            if not torch.isfinite(loss):
                raise ValueError('Nonfinite MSE loss')
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 5, error_if_nonfinite=True)
            opt.step()
        net.eval()
        with torch.no_grad():
            scores = net(xv).squeeze(-1)
            vals = np.array([growth(scores, mv, rv, cfg).item() for cfg in c.STAGE2])
        if not np.isfinite(vals).all():
            raise ValueError('Nonfinite MSE checkpoint objective')
        for k in np.flatnonzero(vals > best+1e-7):
            best[k], best_epochs[k], best_states[k] = vals[k], epoch, state(net)
        if np.all(epoch-best_epochs >= 30):
            break
    mse_epochs = epoch
    outputs = np.empty((2, 12, stop-cut, X.shape[1]), np.float32)
    meta = []
    for k, cfg in enumerate(c.STAGE2):
        net.load_state_dict(best_states[k])
        net.eval()
        with torch.no_grad():
            outputs[0, k] = net(xp).squeeze(-1).numpy()
        initial = float(best[k])
        fine_best, fine_epoch, fine_state = initial, 0, best_states[k]
        torch.manual_seed(seed)
        rng = np.random.default_rng(seed)
        opt = torch.optim.AdamW(net.parameters(), lr=.0003, weight_decay=.01)
        for epoch in range(1, direct_max+1):
            quiet_pause(job)
            net.train()
            order = rng.permutation(len(tr))
            for offset in range(0, len(tr), 32):
                ix = order[offset:offset+32]
                loss = -100*growth(net(xt[ix]).squeeze(-1), mt[ix], rt[ix], cfg)
                if not torch.isfinite(loss):
                    raise ValueError(f'Nonfinite direct loss {cfg["id"]}')
                opt.zero_grad(); loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 5, error_if_nonfinite=True)
                opt.step()
            net.eval()
            with torch.no_grad():
                value = growth(net(xv).squeeze(-1), mv, rv, cfg).item()
            if not np.isfinite(value):
                raise ValueError('Nonfinite direct validation objective')
            if value > fine_best + 1e-7:
                fine_best, fine_epoch, fine_state = value, epoch, state(net)
            if epoch-fine_epoch >= 20:
                break
        net.load_state_dict(fine_state)
        net.eval()
        with torch.no_grad():
            outputs[1, k] = net(xp).squeeze(-1).numpy()
        meta.append(dict(config=cfg['id'], mse_checkpoint_epoch=int(best_epochs[k]),
                         mse_validation_log_growth=initial, direct_epochs=epoch,
                         direct_checkpoint_epoch=fine_epoch, direct_validation_log_growth=fine_best))
    assert np.isfinite(outputs).all()
    return dict(cut=cut, draw=draw, member=member, seed=seed, scores=outputs,
                meta=dict(train_indices=tr.tolist(), validation_indices=va.tolist(),
                          prediction_start=cut, prediction_stop=stop, mse_epochs=mse_epochs,
                          candidates=meta, elapsed_seconds=time.monotonic()-begun))
