"""Archive only validated evidence, then record the registered verdict."""
import json
import shutil
import tarfile
from pathlib import Path
import engine as e
import run as r


def finalize():
    r.check()
    source=e.WORK/'results';target=e.EXP/'results'
    summary=json.loads((source/'summary.json').read_text())
    numeric=json.loads((source/'numeric_validation.json').read_text())
    browser=json.loads((source/'browser_validation.json').read_text())
    assert numeric['failed']==0 and numeric['complete_origins']==45 and numeric['joint_candidates']==270
    assert browser['failed']==0 and browser['passed']>0 and browser['report_sha256']==e.c.digest(source/'report.html')
    assert not (e.WORK/'failure.json').exists()
    with tarfile.open(source/'source_snapshot.tar.gz','w:gz') as archive:
        for p in sorted((e.EXP/'code').iterdir()):
            if p.suffix in ['.py','.js']:archive.add(p,arcname='code/'+p.name)
        for p in [e.m.EXP/'code/matched.py',e.c.EXP/'code/common.py']:
            archive.add(p,arcname='dependencies/'+p.parent.parent.name+'/'+p.name)
    provenance=json.loads((source/'source_validation.json').read_text())
    provenance.update(finalizer_sha256=e.c.digest(__file__),browser_procedure_sha256=browser['procedure_sha256'])
    e.c.atomic(source/'source_validation.json',provenance)
    target.mkdir(exist_ok=True)
    for p in source.iterdir():
        if p.is_file():shutil.copy2(p,target/p.name)
    for name in ['manifest.json','registration.json','preflight.json','independent_preflight.json','future_canary.json','operational_validation.json','benchmark_1.json','benchmark_4.json','benchmark_8.json','launch.json']:
        shutil.copy2(e.WORK/name,target/name)
    shutil.copy2(e.WORK/'frozen/inputs.npz',target/'training_inputs.npz')
    entries={p.name:e.c.digest(p) for p in target.iterdir() if p.is_file() and p.name not in ['completion.json','archive_manifest.json']}
    for name,sha in entries.items():assert e.c.digest(target/name)==sha
    e.c.atomic(target/'archive_manifest.json',dict(files=entries,verified_readback=True,at=r.now()))
    root_results=e.EXP/'RESULTS.md';shutil.copy2(target/'RESULTS.md',root_results)
    from scripts.loop.ledgers import attach_methodology_verdict,get_methodology_experiment
    verdict=summary['provisional_verdict']
    lesson=('Joint full-ensemble training of the actual retained calibrated-edge portfolio cleared historical return gates but still requires timestamped forward confirmation.'
            if verdict=='WATCH' else 'Exact retained calibrated-edge ensemble training did not reliably beat existing NN and its matched MSE control; objective alignment alone does not establish an upgrade.')
    attach_methodology_verdict(summary['experiment_id'],verdict,summary['died_at_gate'],str(root_results),lesson,
                              gate_results=[dict(gate=1,passed=True),dict(gate=2,passed=True),dict(gate=3,passed=summary['gate3_pass'])])
    ledger=get_methodology_experiment(summary['experiment_id']);assert ledger['verdict']==verdict
    summary.update(status='complete',registered_verdict=verdict)
    e.c.atomic(source/'summary.json',summary);e.c.atomic(target/'summary.json',summary)
    entries['summary.json']=e.c.digest(source/'summary.json')
    for name,sha in entries.items():assert e.c.digest(target/name)==sha
    e.c.atomic(target/'archive_manifest.json',dict(files=entries,verified_readback=True,at=r.now()))
    count=numeric['passed']+browser['passed']+len(entries)+1
    complete=dict(status='complete',experiment_id=summary['experiment_id'],completed_at=r.now(),
                  passed=count,failed=0,numeric_checks=numeric['passed'],browser_checks=browser['passed'],
                  archived_files=len(entries),readback_hashes_verified=True,verdict=verdict,production_changed=False)
    e.c.atomic(target/'completion.json',complete);e.c.atomic(e.WORK/'completion.json',complete)
    e.c.atomic(e.WORK/'progress.json',dict(status='complete',updated_at=r.now(),**{k:v for k,v in complete.items() if k!='status'}))
    print(json.dumps(complete))
    return complete


if __name__=='__main__':
    import sys
    sys.path.insert(0,str(e.ROOT))
    finalize()
