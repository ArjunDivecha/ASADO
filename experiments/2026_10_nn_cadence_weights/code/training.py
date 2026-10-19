"""Minimal AST adapter to the frozen production trainer; parity is tested.

Only additions: rank-IC stopping and optional prior weights (optimizer reset).
All tensors, training loops and soft-top8 baseline semantics remain original.
"""
import ast
import time
import numpy as np
from scipy.stats import rankdata
import common as c

DATA = None
TRAIN = None


def rank_score(scores, targets, mask):
    vals = []
    for s, y, m in zip(scores, targets, mask):
        a = rankdata(s[m]); b = rankdata(y[m])
        a -= a.mean(); b -= b.mean()
        den = np.sqrt((a*a).sum()*(b*b).sum())
        vals.append(float(a@b/den) if den > 0 else 0.)
    return float(np.mean(vals))


def initialize(data):
    global DATA, TRAIN
    DATA = data
    original = c.original_functions()
    original._torch()
    original._init_worker(*data[:3])
    tree = ast.parse((c.FROZEN/'train_nn.py').read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'train_one')
    class Adapter(ast.NodeTransformer):
        def visit_FunctionDef(self, node):
            if node.name == 'val_score':
                new = ast.parse('''def val_score():
    model.eval()
    with torch.no_grad():
        s = forward(va_idx)
        if job.get('val_metric', 'soft') == 'rank':
            v = rank_score(s.numpy(), Yt[va_idx].numpy(), Mt[va_idx].numpy())
        else:
            z = month_zscore(torch, s, Mt[va_idx])
            mem = soft_topk(z, Mt[va_idx], k, 0.25)
            v = float(wmean(((mem / k) * Yt[va_idx]).sum(dim=1), va_idx))
    model.train()
    return v
''').body[0]
                return ast.copy_location(new, node)
            return self.generic_visit(node)
    fn = Adapter().visit(fn)
    idx = next(i for i, n in enumerate(fn.body) if isinstance(n, ast.Assign)
               and isinstance(n.targets[0], ast.Name) and n.targets[0].id == 'model')
    warm = ast.parse('''if job.get('initial_state'):
    with np.load(job['initial_state'], allow_pickle=False) as saved:
        model.load_state_dict({key: torch.tensor(saved[key]) for key in saved.files})
''').body[0]
    fn.body.insert(idx+1, warm)
    ns = dict(vars(original), rank_score=rank_score)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), 'adapted_train_one', 'exec'), ns)
    TRAIN = ns['train_one']


def worker(job):
    start = time.monotonic()
    assert max(job['tr_months']) < job['cut'] and max(job['va_months']) < job['cut']
    result = TRAIN(job)
    full = result.pop('scores')
    if not np.isfinite(full).all() or not np.isfinite(result['inner_val_soft_excess_pct_month']):
        raise FloatingPointError('Nonfinite training result')
    state = result.pop('state', None)
    end = min(job['cut']+12, len(full))
    pred = full[job['cut']:end].astype(np.float32)
    result.update(seconds_exact=time.monotonic()-start, fit_months=list(map(int, job['tr_months'])),
                  val_months=list(map(int, job['va_months'])), cut=job['cut'], draw=job['draw'],
                  member=job['member'], val_metric=job['val_metric'],
                  parent_sha256=job.get('parent_sha256'))
    return pred, result, state
