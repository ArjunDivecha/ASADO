"""Past-only outer selection and matched compound-return evaluation.

All candidate and decision paths are retained. Stage-one preview is explicitly
partial. Full output requires all 1800 member jobs and zero failed jobs.
"""
import os
for _key in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
    os.environ[_key] = '1'
import argparse
import json
import sqlite3
from datetime import datetime
import numpy as np
import pandas as pd
import common as c

CASES = {'pooled90': [0,1,2], 'draw0': [0], 'draw1000': [1], 'draw2000': [2],
         'without0': [1,2], 'without1000': [0,2], 'without2000': [0,1]}
CONTROLS = ['equal8', 'strong8']
PRIMARY = [f'{stage}_{f}' for stage in ['s1', 's2'] for f in c.FAMILIES]+['combined']


def load_models():
    assert (c.WORK/'needs_analysis.json').exists()
    db = sqlite3.connect(f'file:{c.WORK}/fits.sqlite?mode=ro', uri=True)
    try:
        assert db.execute('SELECT COUNT(*) FROM failures').fetchone()[0] == 0
        rows = db.execute('SELECT cut,draw,member,nrows,scores,metadata FROM fits ORDER BY cut,draw,member').fetchall()
    finally:
        db.close()
    assert len(rows) == 1800
    banks = np.zeros((3, 2, 12, c.END-c.START, 34), float)
    counts = np.zeros((3, c.END-c.START), int)
    audit = []
    for cut, draw, member, n, blob, metadata in rows:
        assert cut in c.CUTS and draw in c.DRAWS and 0 <= member < 30 and n == min(12, c.END-cut)
        values = np.frombuffer(blob, np.float32).reshape(2,12,n,34).astype(np.float64)
        assert np.isfinite(values).all()
        meta = json.loads(metadata)
        assert meta['seed'] == c.seed(cut, draw, member)
        tr, va = c.split(cut, draw)
        assert meta['train_indices'] == tr.tolist() and meta['validation_indices'] == va.tolist()
        assert meta['prediction_start'] == cut and meta['prediction_stop'] == cut+n
        assert len(meta['candidates']) == 12 and 1 <= meta['mse_epochs'] <= 300
        for k, row in enumerate(meta['candidates']):
            assert row['config'] == c.STAGE2[k]['id']
            assert 1 <= row['mse_checkpoint_epoch'] <= meta['mse_epochs']
            assert 0 <= row['direct_checkpoint_epoch'] <= row['direct_epochs'] <= 150
            assert row['direct_validation_log_growth'] >= row['mse_validation_log_growth']-1e-7
            audit.append(dict(cut=cut, draw=draw, member=member, seed=meta['seed'],
                              mse_epochs=meta['mse_epochs'], seconds=meta['elapsed_seconds'], **row))
        di = c.DRAWS.index(draw)
        banks[di,:,:,cut-c.START:cut-c.START+n] += values / 30.
        counts[di,cut-c.START:cut-c.START+n] += 1
    assert np.all(counts == 30)
    return banks, pd.DataFrame(audit)


def metrics(r, w):
    wealth = float(np.prod(1+r))
    return dict(cagr_pct=100*(wealth**(12/len(r))-1), ending_wealth=wealth,
                total_return_pct=100*(wealth-1), mean_held=float(np.mean((w>1e-12).sum(-1))),
                mean_effective_held=float(np.mean(1/(w*w).sum(-1))),
                max_weight_pct=float(w.max()*100))


def bootstrap(returns):
    names = CONTROLS+PRIMARY
    r = np.stack([returns[k] for k in names], axis=-1)
    n = len(r)
    rng = np.random.default_rng(20261019)
    starts = rng.integers(0, n, size=(10000, int(np.ceil(n/12))))
    ix = ((starts[:,:,None]+np.arange(12)) % n).reshape(10000,-1)[:,:n]
    annual = np.expm1(12*np.log1p(r)[ix].mean(axis=1))*100
    actual = np.expm1(12*np.log1p(r).mean(axis=0))*100
    cols, boot, point = [], [], []
    for i, challenger in enumerate(PRIMARY, 2):
        for j, control in enumerate(CONTROLS):
            cols.append((challenger,control))
            boot.append(annual[:,i]-annual[:,j])
            point.append(actual[i]-actual[j])
    samples = np.stack(boot, axis=-1)
    point = np.asarray(point)
    se = samples.std(0, ddof=1)
    z = np.divide(samples-point, se, out=np.zeros_like(samples), where=se>1e-12)
    q = float(np.quantile(np.abs(z).max(axis=1), .95))
    rows = [dict(book=k, control=v, cagr_gap_pp=float(point[i]),
                 ordinary_low=float(np.quantile(samples[:,i], .025)),
                 ordinary_high=float(np.quantile(samples[:,i], .975)),
                 simultaneous_low=float(point[i]-q*se[i]), simultaneous_high=float(point[i]+q*se[i]))
            for i,(k,v) in enumerate(cols)]
    frame = pd.DataFrame(rows)
    winners = [k for k in PRIMARY if (frame[frame.book == k].simultaneous_low > 0).all()]
    return frame, dict(seed=20261019, replicates=10000, block_months=12,
                       simultaneous_quantile=q, historical_gate_pass=bool(winners), passing_books=winners)


def run(partial=False):
    manifest = c.check_hashes()
    data = c.arrays()
    _, Y, M, dates, countries, R = data
    controls = c.control_scores(dates, countries)
    models, fit_audit = (None, None) if partial else load_models()
    out = c.WORK/('stage1_preview' if partial else 'results')
    out.mkdir(exist_ok=True)
    monthly, summaries, choices, eras, cand_returns = [], [], [], [], []
    evidence = dict(dates=dates[c.EVAL:].astype(str).to_numpy(dtype=str), countries=np.array(countries),
                    realized=R[c.START:], eligible=M[c.START:])
    pooled_returns = None
    for case, draw_ix in CASES.items():
        original = controls[draw_ix].mean(0)
        candidate_w = list(c.stage1(original, M, Y))
        ids = [cfg['id'] for cfg in c.STAGE1]
        groups = {f's1_{f}':[i for i,cfg in enumerate(c.STAGE1) if cfg['family'] == f] for f in c.FAMILIES}
        if not partial:
            scores = models[draw_ix].mean(0)
            for kind, prefix in enumerate(['mse', 's2']):
                for k, cfg in enumerate(c.STAGE2):
                    z = c.standardize(scores[kind,k], M[c.START:])[0]
                    key = f'{prefix}_{cfg["family"]}'
                    groups.setdefault(key, []).append(len(ids))
                    ids.append(prefix+'_'+cfg['id'])
                    candidate_w.append(c.allocate(z, M[c.START:], cfg['family'], cfg['param']))
        candidate_w = np.asarray(candidate_w)
        returns = (candidate_w*np.nan_to_num(R[c.START:])[None]).sum(-1)
        for i, key in enumerate(ids):
            cand_returns.extend(dict(case=case, candidate=key, date=str(date.date()), returns=float(ret))
                                for date,ret in zip(dates[c.START:],returns[i]))
        groups['s1_overall'] = list(range(42))
        if not partial:
            groups['s2_overall'] = list(range(54,66))
            groups['combined'] = list(range(42))+list(range(54,66))
        books = {name:c.control_weights(original[60:], M[60:], strong=name=='strong8')[c.EVAL-60:]
                 for name in CONTROLS}
        for name, indexes in groups.items():
            w, decisions = c.select(candidate_w[indexes], R[c.START:], [ids[i] for i in indexes])
            books[name] = w
            choices.extend(dict(case=case, book=name, **d) for d in decisions)
        assert len(books) == (7 if partial else 17)
        booknames = list(books)
        for name, w in books.items():
            r = (w*np.nan_to_num(R[c.EVAL:])).sum(-1)
            summaries.append(dict(case=case, book=name, **metrics(r,w)))
            monthly.extend(dict(case=case, book=name, date=str(date.date()), returns=float(ret),
                                held=int((ww>1e-12).sum()), effective_held=float(1/(ww*ww).sum()),
                                max_weight=float(ww.max())) for date,ret,ww in zip(dates[c.EVAL:],r,w))
            periods = {'first88':np.arange(88), 'last88':np.arange(88,176),
                       '2020plus':np.flatnonzero(dates[c.EVAL:].year >= 2020)}
            periods.update({str(year):np.flatnonzero(dates[c.EVAL:].year == year)
                            for year in sorted(set(dates[c.EVAL:].year))})
            for period, ix in periods.items():
                eras.append(dict(case=case,book=name,period=period,months=len(ix),**metrics(r[ix],w[ix])))
        evidence[case+'_candidate_weights'] = candidate_w
        evidence[case+'_book_weights'] = np.asarray([books[k] for k in booknames])
        if case == 'pooled90':
            pooled_returns = {k:(w*np.nan_to_num(R[c.EVAL:])).sum(-1) for k,w in books.items()}
    summary = pd.DataFrame(summaries)
    for control in CONTROLS:
        bycase = summary[summary.book == control].set_index('case').cagr_pct
        summary['gap_vs_'+control+'_pp'] = summary.cagr_pct-summary['case'].map(bycase)
    summary.to_csv(out/'portfolio_summary.csv', index=False)
    pd.DataFrame(monthly).to_csv(out/'monthly.csv', index=False)
    pd.DataFrame(cand_returns).to_csv(out/'candidate_monthly.csv', index=False)
    pd.DataFrame(eras).to_csv(out/'era_returns.csv', index=False)
    c.atomic(out/'choices.json', choices)
    evidence['candidate_ids'], evidence['book_ids'] = np.array(ids), np.array(booknames)
    np.savez_compressed(out/'weights.npz', **evidence)
    result = dict(experiment_id=manifest['experiment_id'], status='stage1_partial' if partial else 'awaiting_validation',
                  generated_at=datetime.now().astimezone().isoformat(), start=str(dates[c.EVAL].date()),
                  end=str(dates[-1].date()), months=176, candidates=len(ids), cases=7,
                  books=len(booknames), objective='Gross compounded total return; no IR, turnover or drawdown objective',
                  historical_not_forward=True, production_changed=False,
                  pooled=summary[summary['case']=='pooled90'].to_dict('records'))
    if not partial:
        contrasts, inference = bootstrap(pooled_returns)
        contrasts.to_csv(out/'contrasts.csv', index=False)
        fit_audit.to_csv(out/'training_accounting.csv', index=False)
        np.savez_compressed(out/'mean_scores.npz', banks=models)
        result.update(inference=inference, completed_member_jobs=1800, completed_training_phases=23400)
        c.atomic(c.WORK/'needs_final_validation.json', dict(results=str(out), experiment_id=manifest['experiment_id']))
    c.atomic(out/'summary.json', result)
    print(summary[summary['case']=='pooled90'].to_string(index=False))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage1', action='store_true')
    args = parser.parse_args()
    run(partial=args.stage1)
