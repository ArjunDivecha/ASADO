"""Frozen inputs and allocation contracts for the preregistered adaptive NN study.

Reads prior experiment snapshots only; writes this experiment's scratch space.
No database or production access. Version 1, 2026-10-19.
"""
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path('/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO')
EXP = ROOT / 'experiments/2026_10_nn_adaptive_selection'
CODE = EXP / 'code'
WORK = ROOT / 'Data/work/experiments/nn_adaptive_selection'
FROZEN = WORK / 'frozen'
OLD = ROOT / 'Data/work/experiments/nn_cadence_weights'
DRAWS = [0, 1000, 2000]
START, EVAL, END = 84, 144, 320
CUTS = list(range(START, END, 12))
FAMILIES = ['softmax', 'sparsemax', 'entmax', 'positive']
STAGE2 = [dict(id=f'{f}_p{p:g}', family=f, param=p)
          for f in FAMILIES for p in ([0., .5, 1.] if f == 'positive' else [.5, 1., 2.])]
STAGE1 = [dict(id=f's1_{f}_{s}_p{p:g}', family=f, scale=s, param=p)
          for f in FAMILIES for s in ['cross', 'trailing']
          for p in ([0., .0025, .005] if f == 'positive' else [.25, .5, 1., 2., 4., 8.])]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False, default=str))
    tmp.replace(path)


def freeze():
    FROZEN.mkdir(parents=True, exist_ok=True)
    prior = json.loads((OLD / 'inputs.json').read_text())
    inputs = {name: OLD / 'frozen' / name for name in prior}
    inputs['control_monthly.csv'] = ROOT / 'experiments/2026_10_nn_cadence_weights/results/monthly.csv'
    records = {}
    for name, src in inputs.items():
        if name in prior:
            assert digest(src) == prior[name]['sha256'], name
        dst = FROZEN / name
        if not dst.exists():
            shutil.copy2(src, dst)
        assert digest(src) == digest(dst), name
        records[name] = dict(source=str(src), sha256=digest(dst))
    path = WORK / 'inputs.json'
    if path.exists():
        assert json.loads(path.read_text()) == records
    else:
        atomic(path, records)
    return records


def check_hashes():
    manifest = json.loads((WORK / 'manifest.json').read_text())
    assert digest(EXP / 'PREREG.md') == manifest['prereg_sha256']
    for name, record in manifest['inputs'].items():
        assert digest(FROZEN / name) == record['sha256'], name
    for name, sha in manifest['training_code'].items():
        assert digest(CODE / name) == sha, name
    return manifest


def arrays():
    p = pd.read_parquet(FROZEN / 'panel.parquet').sort_values(['date', 'country'])
    fs = json.loads((FROZEN / 'factors.json').read_text())['factors']
    features = [f['variable'] for f in fs]
    sources = sorted({f['source'] for f in fs})
    dates = pd.DatetimeIndex(sorted(p.date.unique()))
    countries = sorted(p.country.unique())
    assert len(features) == 232 and len(countries) == 34 and len(dates) == END
    assert not p.duplicated(['date', 'country']).any()
    present = np.stack([p[[f['variable'] for f in fs if f['source'] == s]].notna().mean(axis=1)
                        for s in sources], axis=1)
    x = np.hstack([np.nan_to_num(np.clip(p[features].to_numpy(float), -5, 5), nan=0), present])
    mi, ci = dates.get_indexer(p.date), pd.Index(countries).get_indexer(p.country)
    X = np.zeros((END, 34, 243), np.float32)
    Y = np.zeros((END, 34), np.float32)
    R = np.full(Y.shape, np.nan)
    M = np.zeros(Y.shape, bool)
    X[mi, ci], Y[mi, ci] = x.astype(np.float32), p.fwd_excess.to_numpy(np.float32)
    R[mi, ci], M[mi, ci] = p.fwd_ret.to_numpy(float), True
    assert np.isfinite(X).all() and np.isfinite(Y).all() and np.isfinite(R[M]).all()
    assert np.all(R[M] > -1)
    assert dates[START] == pd.Timestamp('2007-02-01') and dates[EVAL] == pd.Timestamp('2012-02-01')
    return X, Y, M, dates, countries, R


def control_scores(dates, countries):
    banks = []
    for d in DRAWS:
        p = pd.read_parquet(FROZEN / f'predictions_{d}.parquet').query("model == 'nn_mse'")
        banks.append(p.pivot(index='date', columns='country', values='score')
                     .reindex(index=dates, columns=countries).to_numpy())
    return np.asarray(banks)


def split(cut, draw):
    prior = np.arange(cut - 60, cut)
    va = np.sort(np.random.default_rng(draw + (cut - 60) // 12 + 1000).permutation(prior)[:7])
    tr = np.setdiff1d(prior, va)
    assert len(tr) == 53 and len(va) == 7 and max(tr.max(), va.max()) < cut
    return tr, va


def seed(cut, draw, member):
    return (draw + (cut - 60) // 12) * 100 + member


def standardize(scores, mask):
    scores = np.where(mask, scores, 0.)
    n = mask.sum(axis=-1, keepdims=True)
    mu = scores.sum(axis=-1, keepdims=True) / n
    centered = np.where(mask, scores - mu, 0.)
    sd = np.sqrt((centered ** 2).sum(axis=-1, keepdims=True) / n)
    return centered / np.maximum(sd, 1e-8), centered, sd


def allocate(z, mask, family, param):
    """Independent NumPy reference; entmax uses a scalar threshold bisection."""
    z, mask = np.asarray(z, float), np.asarray(mask, bool)
    result = np.zeros_like(z)
    for out, row, m in zip(result.reshape(-1, z.shape[-1]), z.reshape(-1, z.shape[-1]),
                           mask.reshape(-1, z.shape[-1])):
        v = row[m]
        assert len(v) and np.isfinite(v).all()
        if family == 'positive':
            w = np.maximum(v - param, 0)
            w = w / w.sum() if w.sum() > 0 else np.ones(len(v)) / len(v)
        elif family == 'softmax':
            x = (v - v.max()) / param
            w = np.exp(x)
            w /= w.sum()
        elif family == 'sparsemax':
            x = (v - v.max()) / param
            u = np.sort(x)[::-1]
            k = np.flatnonzero(1 + np.arange(1, len(u) + 1) * u > np.cumsum(u))[-1] + 1
            w = np.maximum(x - (u[:k].sum() - 1) / k, 0)
        elif family == 'entmax':
            x = (v - v.max()) / (2 * param)
            lo, hi = x.min() - 1, x.max()
            for _ in range(55):
                mid = (lo + hi) / 2
                if (np.maximum(x - mid, 0) ** 2).sum() > 1:
                    lo = mid
                else:
                    hi = mid
            w = np.maximum(x - (lo + hi) / 2, 0) ** 2
        else:
            raise ValueError(family)
        out[m] = w
    assert np.isfinite(result).all() and np.min(result) >= 0
    assert np.max(np.abs(result.sum(axis=-1) - 1)) < 1e-9
    return result


def stage1(scores, M, Y):
    """Returns all weights from START, with strictly lagged scaling/calibration."""
    cross, centered, sd = standardize(scores[60:], M[60:])
    trailing = np.zeros_like(cross)
    trailing[0] = cross[0]
    for i in range(1, len(cross)):
        trailing[i] = centered[i] / max(float(np.sqrt(np.mean(sd[max(0, i-60):i] ** 2))), 1e-8)
    transformed = {'cross': cross, 'trailing': trailing}
    output = []
    for cfg in STAGE1:
        u = transformed[cfg['scale']]
        if cfg['family'] != 'positive':
            w = allocate(u[24:], M[START:], cfg['family'], cfg['param'])
        else:
            w = []
            for i in range(24, len(u)):
                lo = max(0, i - 60)
                mm = M[60 + lo:60 + i]
                xx, yy = u[lo:i], Y[60 + lo:60 + i].astype(float)
                obs_w = mm / mm.sum(axis=1, keepdims=True)
                den = obs_w.sum()
                mx, my = (xx * obs_w).sum() / den, (yy * obs_w).sum() / den
                var = ((xx - mx) ** 2 * obs_w).sum()
                slope = max(0., float(((xx - mx) * (yy - my) * obs_w).sum() / max(var, 1e-16)))
                calibrated = (my - slope * mx) + slope * u[i]
                w.append(allocate(calibrated[None], M[60+i:61+i], 'positive', cfg['param'])[0])
            w = np.asarray(w)
        output.append(w)
    return np.asarray(output)


def control_weights(scores, M, strong=False):
    out = np.zeros_like(scores)
    held = set()
    for t in range(len(scores)):
        names = np.flatnonzero(M[t])
        order = names[np.argsort(-scores[t, names], kind='stable')]
        keep = [i for i in order[:16] if i in held]
        fill = [i for i in order if i not in held][:8-len(keep)]
        held = set(keep + fill)
        choose = [i for i in order if i in held]
        assert len(choose) == 8
        w = np.arange(8, 0, -1, dtype=float) if strong else np.ones(8)
        out[t, choose] = w / w.sum()
    return out


def select(weights, R, ids, start=60):
    """Annual return-only outer tuning; candidate histories all begin at START."""
    returns = (weights * np.nan_to_num(R)[None]).sum(axis=-1)
    assert np.isfinite(returns).all() and np.all(returns > -1)
    chosen = np.empty((len(R)-start, R.shape[-1]))
    decisions = []
    for cut in range(start, len(R), 12):
        obj = np.log1p(returns[:, cut-60:cut]).mean(axis=1)
        near = np.flatnonzero(obj >= obj.max() - 1e-12)
        best = min(near, key=lambda i: ids[i])
        stop = min(cut + 12, len(R))
        chosen[cut-start:stop-start] = weights[best, cut:stop]
        decisions.append(dict(cut=cut+START, train_start=cut+START-60, train_end=cut+START-1,
                              stop=stop+START, selected=ids[best],
                              objectives={k: float(v) for k, v in zip(ids, obj)}))
    return chosen, decisions
