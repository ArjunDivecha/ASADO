"""Frozen v6d inputs and deterministic experiment contracts.

Inputs: existing T2 NN v6d panel, manifest, trainer and annual predictions.
Outputs: ASADO/Data/work/experiments/nn_cadence_weights only.
No production database access. Version1, 2026-10-19.
"""
import ast
import hashlib
import json
import shutil
import time
import types
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path('/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO')
NN = Path('/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN')
CODE = Path(__file__).resolve().parent
ARCHIVE = ROOT / 'experiments/2026_10_nn_cadence_weights'
WORK = ROOT / 'Data/work/experiments/nn_cadence_weights'
FROZEN = WORK / 'frozen'
DRAWS = [0, 1000, 2000]
RUNS = ['walk_20261018_151049_v6d_prod_s0', 'walk_20261018_151206_v6d_prod_s1000',
        'walk_20261018_151322_v6d_prod_s2000']
TOTAL = 72090


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic(path, obj):
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(obj, indent=2, allow_nan=False, default=str))
    temp.replace(path)


def prepare():
    FROZEN.mkdir(parents=True, exist_ok=True)
    pairs = {'panel.parquet': NN/'Data/panel_v6d_prod/feature_panel_v6d_prod.parquet',
             'factors.json': NN/'rank_model/factor_set_v6d_prod.json',
             'train_nn.py': NN/'rank_model/train_nn.py',
             'hysteresis.py': NN/'rank_model/hysteresis.py',
             'production_recipe.py': NN/'production/run_monthly.py',
             'v6d_summary.json': NN/'rank_model/results/issue6_v6d_20261018_151045/summary.json'}
    pairs.update({f'predictions_{d}.parquet': NN/'rank_model/results'/r/'predictions_oos.parquet'
                  for d, r in zip(DRAWS, RUNS)})
    records = {}
    for name, src in pairs.items():
        dst = FROZEN/name
        if not dst.exists():
            shutil.copy2(src, dst)
        assert digest(src) == digest(dst), f'Frozen input differs: {name}'
        records[name] = {'source': str(src), 'sha256': digest(dst)}
    path = WORK/'inputs.json'
    if path.exists():
        assert json.loads(path.read_text()) == records
    else:
        atomic(path, records)
    return records


def check_hashes():
    manifest = json.loads((WORK/'manifest.json').read_text())
    assert digest(ARCHIVE/'PREREG.md') == manifest['prereg_sha256']
    for name, record in manifest['inputs'].items():
        assert digest(FROZEN/name) == record['sha256'], name
    for name, sha in manifest['training_code'].items():
        assert digest(CODE/name) == sha, name
    return manifest


def arrays():
    panel = pd.read_parquet(FROZEN/'panel.parquet').sort_values(['date', 'country']).reset_index(drop=True)
    fs = json.loads((FROZEN/'factors.json').read_text())
    features = [f['variable'] for f in fs['factors']]
    sources = sorted({f['source'] for f in fs['factors']})
    dates = pd.DatetimeIndex(sorted(panel.date.unique()))
    countries = sorted(panel.country.unique())
    assert len(features) == 232 and len(countries) == 34 and len(dates) == 320
    assert not panel.duplicated(['date', 'country']).any()
    present = np.stack([panel[[f['variable'] for f in fs['factors'] if f['source'] == s]].notna().mean(axis=1)
                        for s in sources], axis=1)
    x = np.hstack([np.nan_to_num(np.clip(panel[features].to_numpy(float), -5, 5), nan=0), present])
    mi = dates.get_indexer(panel.date)
    ci = pd.Index(countries).get_indexer(panel.country)
    X = np.zeros((len(dates), len(countries), x.shape[-1]), np.float32)
    Y = np.zeros((len(dates), len(countries)), np.float32)
    R = np.full(Y.shape, np.nan)
    M = np.zeros(Y.shape, bool)
    X[mi,ci] = x.astype(np.float32)
    Y[mi,ci] = panel.fwd_excess.to_numpy(np.float32)
    R[mi,ci] = panel.fwd_ret.to_numpy(float)
    M[mi,ci] = True
    assert np.isfinite(X).all() and np.isfinite(Y).all() and np.isfinite(R[M]).all()
    bench = panel.groupby('date').bench_ret.first().reindex(dates).to_numpy()
    assert panel.groupby('date').bench_ret.nunique().max() == 1
    assert np.max(np.abs(bench-np.nanmean(R, axis=1))) < 1e-10
    return X, Y, M, dates, countries, R, panel


def original_functions():
    names = {'_torch', 'build_model', 'make_soft_topk', 'month_zscore', '_init_worker', 'train_one'}
    tree = ast.parse((FROZEN/'train_nn.py').read_text())
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(funcs) == len(names)
    ns = dict(np=np, time=time, _DATA={})
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(FROZEN/'train_nn.py'), 'exec'), ns)
    return types.SimpleNamespace(**ns)


def split(cut, draw, canonical=False):
    prior = np.arange(cut-60, cut)
    if canonical:
        fi = (cut-60)//12
        validation = np.sort(np.random.default_rng(draw+fi+1000).permutation(prior)[:7])
    else:
        residues = np.random.default_rng(20261019+draw).choice(60, 7, replace=False)
        validation = prior[np.isin(prior % 60, residues)]
    fit = np.setdiff1d(prior, validation)
    assert len(fit) == 53 and len(validation) == 7 and validation.max() < cut
    return fit, validation


def seed(cut, draw, member, dates, canonical=False):
    if canonical:
        return (draw+(cut-60)//12)*100+member
    body = f'nn_cadence_v1|{dates[cut].date()}|{draw}|{member}'
    return int.from_bytes(hashlib.sha256(body.encode()).digest()[:4], 'big')


def job(mode, cut, draw, member, dates):
    fit, validation = split(cut, draw, mode == 'canonical')
    return dict(mode=mode, cut=cut, draw=draw, member=member,
                seed=seed(cut, draw, member, dates, mode == 'canonical'),
                tr_months=fit, va_months=validation, hidden=[256, 128], dropout=.15,
                lr=.001, weight_decay=.01, k=8, tau=.5, batch_months=32,
                epochs=300, patience=30, objective='mse', split=f'{mode}_{cut}', tag='real',
                val_metric='rank' if mode == 'rank' else 'soft',
                return_state=(mode == 'warm' or (mode == 'soft' and cut == 60)))


def control_scores(dates, countries):
    out = []
    for d in DRAWS:
        p = pd.read_parquet(FROZEN/f'predictions_{d}.parquet').query("model == 'nn_mse'")
        out.append(p.pivot(index='date', columns='country', values='score').reindex(index=dates, columns=countries).to_numpy())
    return np.asarray(out)


def basket_engine():
    tree = ast.parse((FROZEN/'hysteresis.py').read_text())
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'build_baskets']
    ns = dict(pd=pd, np=np)
    exec(compile(ast.Module(body=funcs, type_ignores=[]), 'frozen_hysteresis', 'exec'), ns)
    return ns['build_baskets']
