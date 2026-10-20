"""Archive only independently validated results, then record methodology verdict.

No production changes. Ledger writes use the authorized front-door API.
Completion requires readback hashes and a real desktop/mobile browser proof.
"""
import importlib.metadata
import json
import shutil
import sys
import tarfile
from datetime import datetime
import pandas as pd
import common as c


def main():
    assert not (c.WORK/'AUDIT_HOLD.json').exists(), 'User challenge remains unresolved; no finalization permitted.'
    manifest=c.check_hashes()
    out=c.WORK/'results'
    summary=json.loads((out/'summary.json').read_text())
    numeric=json.loads((out/'numeric_validation.json').read_text())
    browser=json.loads((out/'browser_validation.json').read_text())
    preflight=json.loads((c.WORK/'preflight.json').read_text())
    assert numeric['status']=='passed' and not numeric['partial']
    assert browser['status']=='passed' and browser['report_sha256']==c.digest(out/'report.html')
    assert browser['desktop'] and browser['mobile'] and browser['plots'] and browser['links'] and browser['visual_review']
    assert summary['completed_member_jobs']==1800 and summary['completed_training_phases']==23400
    stats=pd.read_csv(out/'portfolio_summary.csv')
    pooled=stats[stats['case']=='pooled90'].set_index('book')
    passed=summary['inference']['historical_gate_pass']
    verdict='WATCH' if passed else 'DEAD'
    lesson=('Portfolio aligned objectives and adaptive allocation require forward confirmation despite historical improvement; history and factor selection were previously inspected.'
            if passed else 'Past only tuning of adaptive allocations and direct compound return objectives did not establish a CAGR improvement over both frozen eight name controls; do not mistake objective alignment for demonstrated generalization.')
    lines=['# Adaptive NN allocation and objective retraining', '',
           f'Trial: {manifest["experiment_id"]}. Verdict: **{verdict}**. Production unchanged.', '',
           'Evaluation: February 2012-September 2026, 176 matched months. Gross compounded total return is the sole selection objective.', '',
           '| Portfolio | CAGR | Total return | $1 becomes | vs equal8 pp | vs strong8 pp |',
           '|---|---:|---:|---:|---:|---:|']
    for key,row in pooled.iterrows():
        lines.append(f'| {key} | {row.cagr_pct:.3f}% | {row.total_return_pct:.2f}% | {row.ending_wealth:.4f} | {row.gap_vs_equal8_pp:+.3f} | {row.gap_vs_strong8_pp:+.3f} |')
    lines += ['', 'All 1,800 member jobs completed, comprising 1,800 shared MSE trajectories and 21,600 direct fine-tunes. No incomplete ensembles are reported.', '',
              '42 existing-forecast allocations, 12 direct objectives and 12 matched growth-stopped MSE checkpoint controls; seven ensemble cases and 17 portfolio policies. Every annual outer choice uses the preceding 60 candidate months. No IR, turnover, drawdown or cost penalty.', '',
              'Gate 3 requires a primary challenger to have positive simultaneous 95% lower CAGR-difference bounds against BOTH frozen controls. The 18 paired comparisons use 10,000 circular 12-month block bootstraps, conditional on the realized strategy paths, not a bootstrap of the complete training/search procedure.', '',
              'Gate 4 forward timestamped confirmation is NOT RUN. Even historical success is WATCH at most. History and the v6d factor set were already inspected; current-vintage, survivor, screening and index-close limitations remain.', '',
              'The eight-name controls use top-16 retention; challengers are stateless. Therefore removal of fixed K and removal of holding persistence are not separately identified. Direct positive-part scores are allocation logits, not calibrated return forecasts.', '',
              f'Validation: {preflight["passed"]} preflight, {numeric["passed"]} numerical, {browser["passed"]} browser checks. Independent methods: scalar return compounding, SciPy softmax, threshold bisection, bounded weighted least squares, raw-score ensemble reconstruction and bootstrap multiplicity reconstruction.', '',
              'Lesson: '+lesson, '', 'Evidence: report.html, portfolio_summary.csv, contrasts.csv, monthly.csv, candidate_monthly.csv, choices.json, era_returns.csv, weights.npz, training_accounting.csv, mean_scores.npz, numeric_validation.json and browser_validation.json.']
    (out/'RESULTS.md').write_text('\n'.join(lines)+'\n')
    for name in ['manifest.json','inputs.json','preflight.json','benchmark.json']:
        shutil.copy2(c.WORK/name,out/name)
    shutil.copy2(c.EXP/'PREREG.md',out/'PREREG.md')
    versions={pkg:importlib.metadata.version(pkg) for pkg in ['numpy','pandas','scipy','torch','plotly','pyarrow']}
    c.atomic(out/'environment.json',dict(python=sys.version,executable=sys.executable,packages=versions))
    with tarfile.open(out/'source_snapshot.tar.gz','w:gz') as tar:
        for source in sorted(list(c.CODE.glob('*.py'))+list(c.CODE.glob('*.js'))):
            tar.add(source,arcname='code/'+source.name)
        tar.add(c.EXP/'PREREG.md',arcname='PREREG.md')
    destination=c.EXP/'results'
    destination.mkdir(exist_ok=True)
    copied={}
    for source in sorted(out.iterdir()):
        if not source.is_file() or source.name in ['archive_manifest.json','completion.json']:
            continue
        dst=destination/source.name
        shutil.copy2(source,dst)
        assert c.digest(source)==c.digest(dst)
        copied[source.name]=dict(sha256=c.digest(dst),bytes=dst.stat().st_size)
    c.atomic(destination/'archive_manifest.json',dict(files=copied,verified_at=datetime.now().astimezone().isoformat()))
    readback=json.loads((destination/'archive_manifest.json').read_text())
    for name,record in readback['files'].items():
        assert c.digest(destination/name)==record['sha256']
    sys.path.insert(0,str(c.ROOT))
    from scripts.loop.ledgers import attach_methodology_verdict, get_methodology_experiment
    record=get_methodology_experiment(manifest['experiment_id'])
    if record.get('verdict') is None:
        attach_methodology_verdict(manifest['experiment_id'],verdict,None if passed else 3,
                                  str(destination/'RESULTS.md'),lesson,
                                  gate_results=[dict(gate=1,passed=True),dict(gate=2,passed=True),
                                                dict(gate=3,passed=passed),dict(gate=4,passed=False,status='NOT_RUN')])
    record=get_methodology_experiment(manifest['experiment_id'])
    assert record['verdict']==verdict
    complete=dict(experiment_id=manifest['experiment_id'],status='complete',verdict=verdict,
                  completed_at=datetime.now().astimezone().isoformat(),production_changed=False,
                  completed_member_jobs=1800,completed_training_phases=23400,
                  passed_checks=preflight['passed']+numeric['passed']+browser['passed'],
                  archive=str(destination),archive_files=len(copied),ledger_readback_verified=True)
    c.atomic(destination/'completion.json',complete)
    c.atomic(c.WORK/'completion.json',complete)
    assert json.loads((destination/'completion.json').read_text())==complete
    c.atomic(c.WORK/'monitor_state.json',dict(last_status='complete',reported=False,completion=complete))
    progress=json.loads((c.WORK/'progress.json').read_text())
    progress.update(status='complete',stage='validated_and_archived',completed_at=complete['completed_at'])
    c.atomic(c.WORK/'progress.json',progress)
    print(json.dumps(complete,indent=2))


if __name__=='__main__':main()
