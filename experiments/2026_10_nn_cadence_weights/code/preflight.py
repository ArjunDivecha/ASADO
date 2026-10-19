"""Meaningful trainer equivalence, chronology and rank validation checks."""
import json
import numpy as np
from scipy.stats import spearmanr
import common as c
import training


def main():
    c.prepare()
    data = c.arrays()
    checks = []
    def check(name, condition):
        assert condition, name
        checks.append(name)
    training.initialize(data[:4])
    original = c.original_functions()
    original._init_worker(*data[:3])
    j = c.job('canonical', 312, 0, 0, data[3])
    a = original.train_one(j)
    b, meta, _ = training.worker(j)
    check('exact_original_trainer_parity', np.array_equal(a['scores'][312:], b))
    check('same_selected_epoch', a['best_epoch'] == meta['best_epoch'])
    for d in c.DRAWS:
        seen_fit, seen_val = set(), set()
        for cut in range(60, 320):
            fit, val = c.split(cut, d)
            seen_fit.update(fit); seen_val.update(val)
            check(f'past_disjoint_60months_{d}_{cut}', len(set(fit)|set(val)) == 60 and max(fit) < cut and max(val) < cut)
        check(f'permanent_validation_roles_{d}', not (seen_fit & seen_val))
    s = np.array([[1., 1., 3., 4.], [4., 2., 3., 1.]])
    y = np.array([[1., 2., 4., 3.], [1., 3., 2., 4.]])
    check('rank_ties_match_scipy', abs(training.rank_score(s,y,np.ones_like(s,bool))-np.mean([spearmanr(x,z).statistic for x,z in zip(s,y)])) < 1e-12)
    check('rank_constant_is_zero', training.rank_score(np.ones_like(s), y, np.ones_like(s,bool)) == 0)
    j = c.job('soft', 180, 1000, 0, data[3]); j['epochs'] = 8
    normal, _, _ = training.worker(j)
    poison = [a.copy() if isinstance(a,np.ndarray) else a for a in data[:4]]
    poison[1][180:] = 10000
    poison[0][181:] = -10000
    training.initialize(poison)
    bad, _, _ = training.worker(j)
    check('future_features_and_labels_do_not_change_origin_prediction', np.array_equal(normal[0], bad[0]))
    training.initialize(data[:4])
    j['mode'] = 'rank'; j['val_metric'] = 'rank'
    normal, _, _ = training.worker(j)
    training.initialize(poison)
    bad, _, _ = training.worker(j)
    check('rank_stopping_future_poison', np.array_equal(normal[0], bad[0]))
    check('cadence_independent_seed', c.job('soft',180,0,0,data[3])['seed'] == c.job('rank',180,0,0,data[3])['seed'])
    c.atomic(c.WORK/'preflight.json', dict(passed=len(checks), checks=checks))
    print(json.dumps(dict(passed=len(checks))))


if __name__ == '__main__':
    main()
