"""Allocation, gradient, control-replay and causal-boundary checks before launch."""
import json
import numpy as np
import pandas as pd
import torch
import common as c
import training as t


def main():
    c.freeze()
    data = c.arrays()
    X, Y, M, dates, countries, R = data
    checks = []
    def check(name, ok):
        if not bool(ok):
            raise AssertionError(name)
        checks.append(name)

    rng = np.random.default_rng(909)
    for trial in range(5):
        s = rng.normal(size=(7, 34))
        m = rng.random(s.shape) > .15
        if trial == 0:
            s[:] = 0
        z = c.standardize(s, m)[0]
        for cfg in c.STAGE2:
            ref = c.allocate(z, m, cfg['family'], cfg['param'])
            got = t.weights(torch.tensor(s), torch.tensor(m), cfg).detach().numpy()
            check(f'numpy_torch_{trial}_{cfg["id"]}', np.max(abs(got-ref)) < 1e-9)
            check(f'simplex_{trial}_{cfg["id"]}', np.all(got >= 0) and np.max(abs(got.sum(-1)-1)) < 1e-9 and np.all(got[~m] == 0))
            ts = torch.tensor(s, dtype=torch.float32, requires_grad=True)
            wp = t.weights(ts, torch.tensor(m), cfg)
            (wp*torch.tensor(rng.normal(size=s.shape), dtype=torch.float32)).sum().backward()
            check(f'float32_{trial}_{cfg["id"]}', torch.isfinite(ts.grad).all() and
                  torch.isfinite(wp).all() and np.max(abs(wp.detach().numpy()-ref)) < 2e-5)
    for cfg in c.STAGE2:
        s = torch.tensor(rng.normal(size=(2, 11)), requires_grad=True)
        m = torch.ones_like(s, dtype=torch.bool)
        m[:, -2:] = False
        check('gradient_'+cfg['id'], torch.autograd.gradcheck(lambda x: t.weights(x, m, cfg),
                                                            (s,), eps=1e-6, atol=2e-5, rtol=1e-4))
    original = c.control_scores(dates, countries)
    pooled = original.mean(0)
    old = pd.read_csv(c.FROZEN/'control_monthly.csv')
    replay = {}
    for strong, oldname in [(False, 'equal8'), (True, 'steep8')]:
        w = c.control_weights(pooled[60:], M[60:], strong)
        ret = (w*np.nan_to_num(R[60:])).sum(-1)
        prior = old[old.book == f'canonical_12m/{oldname}'].returns.to_numpy()
        diff = float(np.max(abs(ret-prior)))
        check('frozen_control_'+oldname, len(prior) == 260 and diff < 1e-12)
        replay[oldname] = dict(max_monthly_return_error=diff, months=len(ret))
    # Future labels may change outcomes but cannot change earlier weights or decisions.
    s1 = c.stage1(pooled, M, Y)
    poison_cut = 204
    altered = Y.copy(); altered[poison_cut:] = rng.normal(50, 10, altered[poison_cut:].shape)
    poisoned = c.stage1(pooled, M, altered)
    check('calibration_future_poison', np.array_equal(s1[:, :poison_cut-c.START+1], poisoned[:, :poison_cut-c.START+1]))
    chosen, choices = c.select(s1, R[c.START:], [cfg['id'] for cfg in c.STAGE1])
    altered_r = R.copy(); altered_r[poison_cut:] = 2
    chosen_p, choices_p = c.select(s1, altered_r[c.START:], [cfg['id'] for cfg in c.STAGE1])
    check('selection_future_poison', np.array_equal(chosen[:poison_cut-c.EVAL+12], chosen_p[:poison_cut-c.EVAL+12]))
    for d in choices:
        check('selection_chronology_'+str(d['cut']), d['train_end'] < d['cut'] and d['train_start'] == d['cut']-60)
    for cut in c.CUTS:
        for draw in c.DRAWS:
            tr, va = c.split(cut, draw)
            check(f'split_{cut}_{draw}', len(set(tr)&set(va)) == 0 and max(tr.max(), va.max()) < cut)
    # Synthetic training exercises all twelve losses, including initial-checkpoint retention.
    fake = (rng.normal(size=(96, 34, 243)).astype(np.float32),
            rng.normal(0, .03, size=(96, 34)).astype(np.float32),
            np.ones((96, 34), bool), None, None, rng.normal(0, .04, size=(96, 34)))
    t.initialize(fake)
    job = dict(cut=84, draw=0, member=0, test_mse_epochs=2, test_direct_epochs=2)
    a = t.fit(job)
    fake_p = list(fake)
    fake_p[1] = fake[1].copy(); fake_p[1][84:] = 100
    fake_p[5] = fake[5].copy(); fake_p[5][84:] = 100
    t.initialize(tuple(fake_p))
    b = t.fit(job)
    check('training_future_label_poison', np.array_equal(a['scores'], b['scores']))
    check('synthetic_all_phases', a['scores'].shape == (2, 12, 12, 34) and len(a['meta']['candidates']) == 12)
    check('direct_initial_checkpoint_included', all(v['direct_validation_log_growth'] >= v['mse_validation_log_growth']-1e-7 for v in a['meta']['candidates']))
    result = dict(status='passed', checks=checks, passed=len(checks), control_replay=replay,
                  candidate_counts=dict(stage1=len(c.STAGE1), stage2=len(c.STAGE2)),
                  dates=dict(candidate=str(dates[c.START].date()), evaluation=str(dates[c.EVAL].date()), end=str(dates[-1].date())))
    c.atomic(c.WORK/'preflight.json', result)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
