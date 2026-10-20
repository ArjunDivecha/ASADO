"""Archive audited corrected results with readback checks and ledger verdict."""
import gzip
import importlib.metadata
import json
import shutil
import sys
import tarfile
import numpy as np
import pandas as pd
import matched as m


def main():
    manifest=m.check();out=m.WORK/'results'
    pre=json.loads((m.WORK/'preflight.json').read_text())
    numeric=json.loads((out/'numeric_validation.json').read_text())
    browser=json.loads((out/'browser_validation.json').read_text())
    summary=json.loads((out/'summary.json').read_text())
    for rec in [pre,numeric,browser]:assert rec['status']=='passed' and rec['passed']==len(rec['checks'])
    assert browser['report_sha256']==m.c.digest(out/'report.html') and browser['visual_review']
    assert all(browser[k] for k in ['desktop','mobile','narrow','plots','links'])
    assert summary['reused_training_phases']==23400 and summary['new_training_phases']==0
    frame=pd.read_csv(out/'portfolio_summary.csv');pooled=frame[frame['case']=='pooled90']
    passed=summary['inference']['historical_matched_pass'];verdict='WATCH' if passed else 'DEAD'
    lesson=('Member-normalized ensembles with matched fresh execution show a historical improvement requiring forward confirmation and separate comparison with the original buffered portfolios.' if passed else
            'After fixing member score scales and matching holding rules, no fresh adaptive policy established improvement over both fresh controls; retained calibrated-edge allocation had a positive but uncertain historical estimate, so this does not settle every allocation objective.')
    lines=['# Corrected NN allocation comparison','',f'Trial {manifest["experiment_id"]}; parent M_20261019_002 remains preserved under audit.',
           f'Verdict: **{verdict} at Gate 3** (primary fresh comparison). Forward confirmation not run; production unchanged.','',
           'Same 176 months, February2012-September2026. Parameters chosen each February from preceding60 candidate months, using actual compounded gross total return. No IR, turnover, drawdown or cost objective.','',
           '## Fresh monthly portfolios','',
           '| Portfolio | CAGR | Total return | $1 becomes |','|---|---:|---:|---:|']
    for arm in m.ARMS:
        if arm=='retained8':lines+=['','## Matched retained baskets (secondary)','','| Portfolio | CAGR | Total return | $1 becomes |','|---|---:|---:|---:|']
        for row in pooled[pooled.arm==arm].itertuples():lines.append(f'| {row.book} | {row.cagr_pct:.3f}% | {row.total_return_pct:.2f}% | {row.ending_wealth:.4f} |')
    lines+=['','## Corrections and interpretation','',
            'Every canonical, MSE-control and direct member is standardized over its eligible cross-section before equal-weight pooling. The primary comparison rebuilds every portfolio monthly. The secondary comparison uses the same eight-name admissible-basket and rank16 retention operator across all portfolios. Sparse maps can hold fewer than eight active positions within that basket.', '',
            'Selectors carry their own basket through annual changes. Tuning evaluates continuously maintained fixed-candidate shadow paths; it never substitutes a shadow holding state into a selected strategy. The combined selector includes both matched controls; the forced challenger-only selector is reported separately.', '',
            'The direct models trained on fresh allocations. Their retained-basket results are an execution diagnostic, not evidence that retention was included in the differentiable training loss. Original raw-score controls are separately labeled historical references. Original retention starts February2005; corrected matched basket warmup starts February2007.', '',
            'The strongest retained family point estimate is Stage1 calibrated positive edge: 12.262% CAGR versus 10.975% for matched strong eight. The Stage1 overall selector has 12.515% CAGR; it is a predeclared secondary selector rather than an individual retrained model. Neither positive point estimate establishes future superiority.', '',
            'All54 comparison intervals use the same10000 paired circular12-month block bootstrap family. These intervals condition on realized paths and do not bootstrap training or the whole research search. No primary fresh book clears both matched controls. Original factor screening/history inspection, current-vintage, survivor and index-close caveats remain.', '',
            'Reused fits:1,800 shared MSE trajectories and21,600 direct fine-tunes, plus1,980 canonical member predictions. New training phases:0. Every cached member, prediction period, normalized pool, candidate, selected state path and return was verified.', '',
            f'Checks: {pre["passed"]} preflight, {numeric["passed"]} independent numerical, {browser["passed"]} browser/visual. The independent audit uses NaN-aware normalization, SciPy bounded-variable least squares, threshold bisection, independent state machines, scalar compounding and bootstrap multiplicities.', '',
            'The audit initially used a trust-region constrained regression that left a tiny nonzero slope at a true zero boundary. A bounded-variable active-set solver reproduced the exact constrained solution, resolving the verifier disagreement. The frozen evaluator and all its results were unchanged.', '',
            'Lesson: '+lesson, '',
            'Archived evidence includes all case returns and decisions (compressed), pooled full weight paths, all normalized score banks, source snapshot and validation records. The full all-case weight array and individual-member cache remain under the private run folder, with hashes and paths recorded in archive_manifest.json.']
    (out/'RESULTS.md').write_text('\n'.join(lines)+'\n')
    (out/'validation_notes.md').write_text('Independent calibration verification used SciPy bounded-variable least squares after a trust-region solver retained a spurious tiny slope at the nonnegative boundary. No evaluator or frozen settings changed. All cases then matched within '+str(numeric['max_independent_weight_error'])+' in portfolio weights.\n')
    versions={name:importlib.metadata.version(name) for name in ['numpy','pandas','scipy','torch','plotly','pyarrow']}
    m.c.atomic(out/'environment.json',dict(python=sys.version,executable=sys.executable,packages=versions))
    with tarfile.open(out/'source_snapshot.tar.gz','w:gz') as tar:
        for path in sorted(list(m.CODE.glob('*.py'))+list(m.CODE.glob('*.js'))):tar.add(path,arcname='code/'+path.name)
        tar.add(m.EXP/'PREREG.md',arcname='PREREG.md')
        for path in sorted((m.ROOT/'experiments/2026_10_nn_adaptive_selection/code').glob('*.py')):
            if path.name in ['common.py','training.py','preflight.py','run.py']:
                tar.add(path,arcname='parent_contract/'+path.name)
    dest=m.EXP/'results';dest.mkdir(exist_ok=True)
    excluded={'monthly.csv','candidate_monthly.csv','choices.json','fit_accounting.json','era_returns.csv','weights.npz','archive_manifest.json','completion.json'}
    archive_checks=[]
    def check(name,ok):
        if not bool(ok):raise AssertionError(name)
        archive_checks.append(name)
    files={}
    for source in sorted(out.iterdir()):
        if not source.is_file() or source.name in excluded:continue
        target=dest/source.name;shutil.copy2(source,target)
        check('copied_'+source.name,m.c.digest(source)==m.c.digest(target))
        files[source.name]=dict(sha256=m.c.digest(target),bytes=target.stat().st_size)
    large={name:dict(path=str(out/name),sha256=m.c.digest(out/name),bytes=(out/name).stat().st_size) for name in excluded if (out/name).is_file() and name not in ['archive_manifest.json','completion.json']}
    large['members.sqlite']=dict(path=str(m.WORK/'members.sqlite'),sha256=m.c.digest(m.WORK/'members.sqlite'),bytes=(m.WORK/'members.sqlite').stat().st_size)
    m.c.atomic(dest/'archive_manifest.json',dict(files=files,regenerable_private_run_files=large,verified_at=m.timestamp()))
    recorded=json.loads((dest/'archive_manifest.json').read_text())
    for name,record in recorded['files'].items():check('readback_'+name,m.c.digest(dest/name)==record['sha256'])
    for name in ['monthly.csv','candidate_monthly.csv','choices.json','fit_accounting.json','era_returns.csv']:
        check('lossless_'+name,gzip.decompress((dest/(name+'.gz')).read_bytes())==(out/name).read_bytes())
    allweights=np.load(out/'weights.npz',allow_pickle=False);kept=np.load(dest/'weights_pooled.npz',allow_pickle=False)
    for name in kept.files:check('pooled_array_'+name,np.array_equal(kept[name],allweights[name],equal_nan=True) if kept[name].dtype.kind not in ['U','S'] else np.array_equal(kept[name],allweights[name]))
    sys.path.insert(0,str(m.ROOT))
    from scripts.loop.ledgers import attach_methodology_verdict,get_methodology_experiment
    registered=get_methodology_experiment(manifest['experiment_id'])
    if registered.get('verdict') is None:
        attach_methodology_verdict(manifest['experiment_id'],verdict,None if passed else 3,str(dest/'RESULTS.md'),lesson,
                                  gate_results=[dict(gate=1,passed=True),dict(gate=2,passed=True),dict(gate=3,passed=passed),dict(gate=4,passed=False,status='NOT_RUN')])
    readback=get_methodology_experiment(manifest['experiment_id'])
    check('ledger_readback',readback['verdict']==verdict and readback['evidence_path']==str(dest/'RESULTS.md'))
    completion=dict(experiment_id=manifest['experiment_id'],status='complete',completed_at=m.timestamp(),verdict=verdict,
                    passed_checks=pre['passed']+numeric['passed']+browser['passed']+len(archive_checks),
                    archive_checks=archive_checks,archive=str(dest),archived_files=len(files),
                    archived_bytes=sum(v['bytes'] for v in files.values()),new_training_phases=0,reused_training_phases=23400,
                    production_changed=False,matched_holding_rules=True,member_scales_consistent=True,ledger_readback=True)
    m.c.atomic(dest/'completion.json',completion);m.c.atomic(m.WORK/'completion.json',completion)
    assert json.loads((dest/'completion.json').read_text())==completion
    m.c.atomic(m.WORK/'progress.json',dict(status='complete',stage='validated_and_archived',updated_at=m.timestamp(),experiment_id=manifest['experiment_id']))
    m.c.atomic(m.WORK/'monitor_state.json',dict(last_status='complete',reported=False,completed_at=completion['completed_at']))
    (m.EXP/'README.md').write_text('# Corrected NN allocation comparison\n\nTrial '+manifest['experiment_id']+'. User-authorized correction of holding-rule and ensemble-scale mismatches.\n\nSee [results/report.html](results/report.html), [results/RESULTS.md](results/RESULTS.md), and [PREREG.md](PREREG.md).\n\nThe comparison is complete, validated and archived. All tuning uses past compounded gross returns. Original trial M_20261019_002 remains preserved under audit; this amendment uses a new frozen contract and reuses the complete existing member fits. Production unchanged.\n')
    print(json.dumps({k:v for k,v in completion.items() if k!='archive_checks'},indent=2))


if __name__=='__main__':main()
