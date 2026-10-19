"""Archive tested local evidence with hash readback; no ledger or production IO."""
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
from zoneinfo import ZoneInfo

ROOT=Path('/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO')
EXP=ROOT/'experiments/2026_10_nn_hillclimb'
WORK=ROOT/'Data/work/experiments/nn_hillclimb_iterative'
OUT=WORK/'results'
CODE=ROOT/'Data/work/experiments/timestral_zero_shot/worktree/experiments/2026_10_nn_hillclimb'
DEST=EXP/'results'


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    s=json.loads((OUT/'summary.json').read_text());audit=json.loads((OUT/'final_audit.json').read_text());browser=json.loads((OUT/'browser_validation.json').read_text())
    assert s['registration']=='M_20261018_005' and s['independent_checks']==314
    assert audit['passed']==145 and browser['passed']==6 and all(x['passed'] for x in browser['checks'])
    assert audit['source_sha256']==digest(EXP/'final_audit.py')
    if (DEST/'summary.json').exists():assert json.loads((DEST/'summary.json').read_text())['registration']==s['registration']
    DEST.mkdir(exist_ok=True)
    for name,new in [('baseline_validation.json','baseline_validation.json'),('unit_validation.json','preflight_validation.json'),('finalizer_smoke_validation.json','finalizer_smoke_validation.json'),('launch.json','launch.json'),('progress.json','training_progress.json')]:
        shutil.copy2(WORK/name,OUT/new)
    (OUT/'search_events.jsonl.gz').write_bytes(gzip.compress((WORK/'events.jsonl').read_bytes(),mtime=0))
    with tarfile.open(OUT/'source_snapshot.tar.gz','w:gz') as tf:
        for n in ['benchmark.py','trainer.py','search.py','run.py','tests.py','finalize.py','warm_benchmark.py','smoke.py','launch.py','README.md','PREREG_ITERATIVE.md']:
            tf.add(CODE/n,arcname='frozen_nn/'+n)
        for n in ['evaluate.py','hill_evaluate.py']:tf.add(CODE.with_name('2026_10_timestral')/n,arcname='frozen_helpers/'+n)
        for n in ['train_nn.py','train_floor.py']:tf.add(WORK/'frozen'/n,arcname='original_nn/'+n)
        tf.add(ROOT/'Data/work/experiments/timestral_zero_shot_209/frozen/nn_hysteresis.py',arcname='original_nn/nn_hysteresis.py')
        for n in ['final_audit.py','render_report.py','archive_results.py']:tf.add(EXP/n,arcname='postrun/'+n)
    (OUT/'screenshots').mkdir(exist_ok=True)
    for n in ['desktop.png','mobile.png']:shutil.copy2(EXP/'output/playwright'/n,OUT/'screenshots'/n)
    files={}
    for p in sorted(OUT.rglob('*')):
        if not p.is_file() or p.name in ['automatic_report.html','archive_manifest.json','archive_validation.json']:continue
        rel=p.relative_to(OUT);target=DEST/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
        expected=digest(p);assert digest(target)==expected
        files[str(rel)]=dict(sha256=expected,bytes=p.stat().st_size)
    assert json.loads((DEST/'summary.json').read_text())==s
    assert gzip.decompress((DEST/'search_events.jsonl.gz').read_bytes())==(WORK/'events.jsonl').read_bytes()
    report=dict(registration=s['registration'],files=files,cache_retained=str(WORK/'cache.sqlite'),frozen_inputs_retained=str(ROOT/'Data/work/experiments/timestral_zero_shot_209/frozen'),archived_at=datetime.now(ZoneInfo('America/Los_Angeles')).isoformat())
    for folder in [OUT,DEST]:(folder/'archive_manifest.json').write_text(json.dumps(report,indent=2))
    assert digest(OUT/'archive_manifest.json')==digest(DEST/'archive_manifest.json')
    validation=dict(passed=1,check='all_archived_files_hash_readback_and_event_log_decompression',files_verified=len(files),report_sha256=files['report.html']['sha256'],browser_validated_report=True)
    for folder in [OUT,DEST]:(folder/'archive_validation.json').write_text(json.dumps(validation,indent=2))
    print(json.dumps(dict(files_verified=len(files),archive=str(DEST),report_sha256=validation['report_sha256'])))


if __name__=='__main__':main()
