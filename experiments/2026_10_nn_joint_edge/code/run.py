"""Immutable-input, exclusive-lock annual walk-forward runner."""
import argparse
import fcntl
import hashlib
import json
import os
import platform
import shutil
import sys
import time
import traceback
import numpy as np
import pandas as pd
import torch
import engine as e


def now(): return e.m.timestamp()


def prepare():
    e.m.check()
    e.WORK.mkdir(parents=True,exist_ok=True)
    if (e.WORK/'manifest.json').exists():
        check();return
    frozen=e.WORK/'frozen';frozen.mkdir(exist_ok=True)
    X,Y,M,dates,countries,R=e.c.arrays()
    source=e.m.EXP/'results/normalized_scores.npz'
    bank=np.load(source)['canonical'].mean(0)
    np.savez_compressed(frozen/'inputs.npz',X=X,Y=Y,M=M,R=R,
                        dates=dates.strftime('%Y-%m-%d').to_numpy(dtype='U10'),
                        countries=np.array(countries),canonical=bank)
    for name in ['monthly.csv.gz','weights_pooled.npz','original_references.csv','portfolio_summary.csv']:
        shutil.copy2(e.m.EXP/'results'/name,frozen/name)
    deps=[e.m.EXP/'code/matched.py',e.c.EXP/'code/common.py']
    manifest=dict(created_at=now(),inputs={p.name:e.c.digest(p) for p in frozen.iterdir()},
                  source_inputs={str(source):e.c.digest(source)},
                  dependencies={str(p):e.c.digest(p) for p in deps},
                  source={p.name:e.c.digest(p) for p in (e.EXP/'code').glob('*.py') if p.name in ['engine.py','run.py','preflight.py']},
                  prereg_sha256=e.c.digest(e.EXP/'PREREG.md'),threads=8,
                  environment=dict(python=sys.version,torch=torch.__version__,platform=platform.platform()),
                  fitting=dict(repetitions=3,outer_origins=15,members=90,candidates=6,mse_max=120,fine_max=60))
    e.c.atomic(e.WORK/'manifest.json',manifest)


def check():
    manifest=json.loads((e.WORK/'manifest.json').read_text())
    assert e.c.digest(e.EXP/'PREREG.md')==manifest['prereg_sha256']
    for name,sha in manifest['source'].items(): assert e.c.digest(e.EXP/'code'/name)==sha,name
    for name,sha in manifest['inputs'].items(): assert e.c.digest(e.WORK/'frozen'/name)==sha,name
    for name,sha in manifest['dependencies'].items(): assert e.c.digest(name)==sha,name
    return manifest


def load():
    d=np.load(e.WORK/'frozen/inputs.npz')
    return (d['X'],d['Y'],d['M'],pd.DatetimeIndex(d['dates']),d['countries'].tolist(),d['R']),d['canonical']


def initial(canonical,M):
    history={book:canonical.copy() for book in ['joint','mse']}
    held={book:set() for book in history}
    timeline={book:[[]] for book in history}
    for book in history:
        for t in range(84,144):
            _,held[book]=e.basket_path(canonical[t-60:t-59],M[t:t+1],held[book])
            timeline[book].append(sorted(held[book]))
    return history,held,timeline


def choose_cfg(records,book):
    key='validation' if book=='joint' else 'mse_validation'
    best=max(r[key] for r in records)
    return min(r['config'] for r in records if r[key]>=best-1e-12)


def deploy(data,histories,held,timeline,cut,values,meta):
    _,Y,M,dates,_,R=data
    paths={}
    for book in ['joint','mse']:
        cfgid=meta[book+'_selected'];assert cfgid==choose_cfg(meta['candidates'],book)
        cfg=next(v for v in e.CONFIGS if v['id']==cfgid)
        qp=values[cfgid+'_out'] if book=='joint' else values['mse_out']
        weights=[];states=[]
        for j,q in enumerate(qp):
            t=cut+j
            state=e.history_state(histories[book],M,Y,t,cfg['scale'])
            w,held[book]=e.numpy_portfolio(q[None],M[t:t+1],state[None],cfg,held[book])
            weights.append(w[0]);states.append(state)
            histories[book][t-60]=q
            timeline[book].append(sorted(held[book]))
        paths[book+'_weights']=np.array(weights);paths[book+'_states']=np.array(states)
    return paths


def execute():
    manifest=check();torch.set_num_threads(manifest['threads'])
    torch.set_num_interop_threads(1)
    data,canonical=load();M=data[2]
    begun=time.monotonic();done=0;cached=0;durations=[]
    eid=json.loads((e.WORK/'registration.json').read_text())['experiment_id']
    for rep in range(3):
        histories,held,timeline=initial(canonical,M)
        for cut in e.CUTS:
            e.pause();check()
            cache=e.WORK/'fits'/f'rep{rep}_cut{cut}';cache.mkdir(parents=True,exist_ok=True)
            history_hash=hashlib.sha256(b''.join(histories[b][:cut-60].tobytes() for b in ['joint','mse'])).hexdigest()
            t0=time.monotonic()
            def event(**kwargs):
                elapsed=time.monotonic()-begun
                mean=float(np.mean(durations)) if durations else None
                e.c.atomic(e.WORK/'progress.json',dict(status='running',experiment_id=eid,updated_at=now(),
                    repetition=rep,outer_cut=cut,outer_date=str(data[3][cut].date()),
                    completed_outer_ensembles=done,cached_outer_ensembles=cached,total_outer_ensembles=45,
                    completed_joint_candidates=done*6,failed_fits=0,elapsed_seconds=elapsed,
                    current_outer_elapsed_seconds=time.monotonic()-t0,
                    adaptive_remaining_seconds=None if mean is None else (45-done)*mean,
                    **kwargs))
            event(stage='starting',epoch=0,config=None)
            if (cache/'complete.json').exists():
                record=json.loads((cache/'complete.json').read_text())
                assert record['history_sha256']==history_hash
                for name,sha in record['files'].items():assert e.c.digest(cache/name)==sha
                meta=json.loads((cache/'metadata.json').read_text());values=dict(np.load(cache/'scores.npz'))
                cached+=1
            else:
                values,meta,state=e.fit(data,histories,{b:set(timeline[b][cut-60-84]) for b in held},
                                       cut,rep,event)
                np.savez_compressed(cache/'scores.npz',**values)
                e.c.atomic(cache/'metadata.json',meta)
                torch.save(state,cache/'selected_state.pt')
                meta['elapsed_seconds']=time.monotonic()-t0
                e.c.atomic(cache/'metadata.json',meta)
                e.c.atomic(cache/'complete.json',dict(history_sha256=history_hash,completed_at=now(),
                    files={name:e.c.digest(cache/name) for name in ['scores.npz','metadata.json','selected_state.pt']}))
                durations.append(time.monotonic()-t0)
            paths=deploy(data,histories,held,timeline,cut,values,meta)
            np.savez_compressed(cache/'deployed.npz',**paths)
            done+=1
            print(json.dumps(dict(event='outer_complete',repetition=rep,cut=cut,completed=done,
                                  joint=meta['joint_selected'],mse=meta['mse_selected'],
                                  seconds=meta['elapsed_seconds'])),flush=True)
            event(stage='outer_complete',epoch=0,config=None)
        np.savez_compressed(e.WORK/f'history_rep{rep}.npz',**histories)
        e.c.atomic(e.WORK/f'baskets_rep{rep}.json',timeline)
    e.c.atomic(e.WORK/'progress.json',dict(status='awaiting_validation',experiment_id=eid,updated_at=now(),
                completed_outer_ensembles=done,total_outer_ensembles=45,completed_joint_candidates=270,
                failed_fits=0,elapsed_seconds=time.monotonic()-begun))
    e.c.atomic(e.WORK/'needs_final_validation.json',dict(experiment_id=eid,created_at=now()))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare',action='store_true');args=p.parse_args()
    if args.prepare:prepare()
    else:
        e.WORK.mkdir(parents=True,exist_ok=True)
        lock=(e.WORK/'runner.lock').open('w')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        e.c.atomic(e.WORK/'launch.json',dict(pid=os.getpid(),started_at=now(),python=sys.executable))
        try:execute()
        except BaseException as exc:
            e.c.atomic(e.WORK/'failure.json',dict(error=repr(exc),traceback=traceback.format_exc(),at=now()))
            e.c.atomic(e.WORK/'progress.json',dict(status='stopped' if isinstance(exc,InterruptedError) else 'error',
                                                error=repr(exc),updated_at=now()))
            raise
