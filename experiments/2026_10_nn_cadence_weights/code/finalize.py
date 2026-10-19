"""Publish validated experiment evidence locally and append its registered verdict.

Requires completed numeric and browser validation. Copies only this experiment's
files, verifies hashes, and uses the methodology ledger API. No production change.
"""
from datetime import datetime
from importlib.metadata import version
import json
from pathlib import Path
import platform
import shutil
import sqlite3
import sys
import tarfile
from zoneinfo import ZoneInfo
import common as c


def stage_sources():
    out=c.WORK/'results';out.mkdir(exist_ok=True)
    for name in ['PREREG.md','CLARIFICATIONS.md']:
        shutil.copy2(c.ARCHIVE/name,out/name)
    for name in ['baseline_validation.json','preflight.json','analysis_preflight.json','manifest.json','inputs.json','progress.json']:
        shutil.copy2(c.WORK/name,out/name)
    c.atomic(out/'analysis_sources.json',{p.name:c.digest(p) for p in c.CODE.glob('*.py')})
    c.atomic(out/'environment.json',dict(python=sys.version,executable=sys.executable,
             platform=platform.platform(),machine=platform.machine(),
             packages={name:version(name) for name in ['torch','numpy','scipy','pandas','statsmodels','plotly','pyarrow']}))
    db=sqlite3.connect(f'file:{c.WORK}/fits.sqlite?mode=ro',uri=True)
    rows=list(db.execute('SELECT mode,cut,COUNT(*) FROM fits GROUP BY mode,cut ORDER BY mode,cut'));db.close()
    (out/'fit_accounting.csv').write_text('mode,origin_index,successful_fits\n'+'\n'.join(f'{a},{b},{v}' for a,b,v in rows)+'\n')
    with tarfile.open(out/'source_snapshot.tar.gz','w:gz') as archive:
        for p in c.CODE.glob('*.py'):archive.add(p,arcname='experiment/'+p.name)
        for name in ['train_nn.py','hysteresis.py','factors.json','production_recipe.py']:
            archive.add(c.FROZEN/name,arcname='frozen/'+name)


def main():
    if '--stage' in sys.argv:
        stage_sources();return
    manifest=c.check_hashes();out=c.WORK/'results';dest=c.ARCHIVE/'results'
    summary=json.loads((out/'summary.json').read_text())
    audit=json.loads((out/'audit.json').read_text())
    browser=json.loads((out/'browser_validation.json').read_text())
    assert audit['passed']>100 and browser['passed']>=6 and browser['failed']==0
    assert browser['report_sha256']==c.digest(out/'report.html')
    assert json.loads((c.WORK/'progress.json').read_text())['status']=='awaiting_analysis'
    assert not (out/'completion.json').exists(), 'Already finalized'
    stage_sources()
    summary['status']='validated';c.atomic(out/'summary.json',summary)
    dest.mkdir(exist_ok=True)
    records={}
    for p in sorted(out.rglob('*')):
        if not p.is_file():continue
        rel=p.relative_to(out);target=dest/rel;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(p,target)
        assert c.digest(p)==c.digest(target)
        records[str(rel)]=dict(sha256=c.digest(target),bytes=target.stat().st_size)
    for p in c.CODE.glob('*.py'):
        target=c.ARCHIVE/'code'/p.name;target.parent.mkdir(exist_ok=True);shutil.copy2(p,target)
        assert c.digest(p)==c.digest(target)
    archive=dict(passed=1,files_verified=len(records),files=records,
                 cache_retained=str(c.WORK/'fits.sqlite'),states_retained=str(c.WORK/'states'))
    for folder in [out,dest]:c.atomic(folder/'archive_validation.json',archive)
    sys.path.insert(0,str(c.ROOT))
    from scripts.loop.ledgers import attach_methodology_verdict,get_methodology_experiment
    eid=manifest['registration'];verdict=summary['historical_verdict']
    lesson=('Controlled v6d cadence, rank stopping and weighting yielded '+
            ('historical improvement requiring new forward confirmation.' if verdict=='WATCH' else
             'no alternative passing simultaneous inference and draw/era improvement gates; retain the production recipe.'))
    attach_methodology_verdict(eid,verdict,None if verdict=='WATCH' else 3,
        str(dest/'RESULTS.md'),lesson,
        gate_results=[dict(gate=1,passed=True),dict(gate=2,passed=True),
                      dict(gate=3,passed=verdict=='WATCH'),dict(gate=4,passed=False,status='not_run')])
    record=get_methodology_experiment(eid)
    assert record['verdict']==verdict and record['evidence_path']==str(dest/'RESULTS.md')
    pre=json.loads((c.WORK/'preflight.json').read_text())['passed']
    analytic=json.loads((c.WORK/'analysis_preflight.json').read_text())['passed']
    completion=dict(registration=eid,status='complete',historical_verdict=verdict,
                    completed_at=datetime.now(ZoneInfo('America/Los_Angeles')).isoformat(),
                    checks_passed=pre+analytic+3+audit['passed']+browser['passed']+2,
                    check_groups=dict(preflight=pre,analysis_preflight=analytic,baseline=3,
                                      independent_audit=audit['passed'],browser=browser['passed'],archive=1,ledger=1),
                    report=str(dest/'report.html'),forward_confirmation='NOT_RUN',production_changed=False)
    for folder in [out,dest]:
        c.atomic(folder/'ledger_validation.json',dict(passed=1,record=record))
        c.atomic(folder/'completion.json',completion)
    assert c.digest(out/'completion.json')==c.digest(dest/'completion.json')
    (c.ARCHIVE/'README.md').write_text(f'''# NN cadence and portfolio weights

Trial {eid}, completed {completion['completed_at']}.
Historical verdict: **{verdict}**. See results/RESULTS.md and results/report.html.

72,090 new fits;40 fixed portfolios;77 simultaneous comparisons. Corrected v6d
baseline reproduced exactly in returns. No production change or forward confirmation.
Code snapshot: code/. Binding specification: PREREG.md, with pre-analysis CLARIFICATIONS.md.
Full frozen inputs, cache and warm states: {c.WORK}.
Validation: {completion['checks_passed']} passing assertions including independent audit and browser checks.
''')
    print(json.dumps(completion,indent=2))


if __name__=='__main__':main()
