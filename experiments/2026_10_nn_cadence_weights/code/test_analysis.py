"""Independent synthetic accounting, inference and causal-risk tests."""
import json
import numpy as np
import pandas as pd
import statsmodels.api as sm
import common as c
import analysis as a
from audit import reference_books


def main():
    checks=[]
    def check(name,value):
        assert value,name
        checks.append(name)
    rng=np.random.default_rng(473)
    scores=rng.normal(size=(80,34));returns=rng.normal(0,.03,size=scores.shape)
    eligible=np.ones_like(scores,bool);eligible[:20,-2:]=False
    returns[~eligible]=np.nan
    dates=pd.date_range('2010-01-01',periods=80,freq='MS')
    country=[f'C{i:02}' for i in range(34)]
    W=a.weights(scores,eligible,'equal8')
    rows=[]
    for t,dt in enumerate(dates):
        for i in np.flatnonzero(eligible[t]):
            rows.append(dict(date=dt,country=country[i],score=scores[t,i],fwd_ret=returns[t,i],
                             bench_ret=np.nanmean(returns[t]),fwd_excess=returns[t,i]-np.nanmean(returns[t])))
    ref=c.basket_engine()(pd.DataFrame(rows),8,16)
    actual=(W*np.nan_to_num(returns)).sum(axis=1)
    check('independent_original_buffer_engine',np.max(np.abs(ref.basket_ret-actual))<1e-12)
    for rule in a.RULES+['equal16']:
        ww=a.weights(scores,eligible,rule,np.full_like(scores,.1))
        check('fully_invested_'+rule,np.max(abs(ww.sum(1)-1))<1e-12)
        check('inception_exclusions_'+rule,np.all(ww[~eligible]==0))
        check('long_only_'+rule,np.min(ww)>=0)
        if rule in ['mild8','steep8','invvol8']:
            check('identical_held_set_'+rule,np.array_equal(ww>0,W>0))
    check('broad16_max_weight',a.weights(scores,eligible,'broad16').max()<.125)
    vol=a.volatilities(returns)
    changed=returns.copy();changed[55:]=100
    check('risk_estimates_strictly_lagged',np.allclose(vol[:56],a.volatilities(changed)[:56],equal_nan=True))
    b=dict(active=np.array([-.2,.1]),returns=np.array([-.2,.1]),benchmark=np.zeros(2),weights=np.ones((2,1)))
    check('drawdown_includes_initial_wealth',abs(a.metrics(b)['max_drawdown_pct']+20)<1e-12)
    x=rng.normal(.001,.02,260)
    reference=sm.OLS(x,np.ones((260,1))).fit(cov_type='HAC',cov_kwds={'maxlags':6,'use_correction':False})
    check('hac_independent_statsmodels',abs(a.nw(x)['nw_t']-reference.tvalues[0])<1e-12)
    B=a.block_weights(260,200)
    check('bootstrap_weights_normalize',np.max(abs(B.sum(1)-1))<1e-12)
    C,q=a.simultaneous({'a':x,'b':-x,'zero':np.zeros(260)})
    check('simultaneous_intervals_symmetric',abs(C.iloc[0].simultaneous_low+C.iloc[1].simultaneous_high)<1e-12)
    check('zero_contrast_exact',C.iloc[2].simultaneous_low==C.iloc[2].simultaneous_high==0)
    check('multiplicity_critical_positive',q>1)
    data=c.arrays();random_scores=rng.normal(size=(260,34))
    independent=reference_books(random_scores,data)
    for rule in a.RULES:
        actual=a.weights(random_scores,data[2][60:],rule,a.volatilities(data[5])[60:])
        check('independent_weight_reconstruction_'+rule,np.max(abs(actual-independent[rule]))<1e-10)
    c.atomic(c.WORK/'analysis_preflight.json',dict(passed=len(checks),checks=checks))
    print(json.dumps(dict(passed=len(checks))))


if __name__=='__main__':main()
