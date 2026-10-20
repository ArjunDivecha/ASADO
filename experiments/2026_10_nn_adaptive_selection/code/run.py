"""Register, benchmark and supervise isolated adaptive NN training.

Own SQLite and exclusive flock; fixed source hashes; no silent retry. Detached
launch is explicit. STOP_REQUESTED drains existing jobs, then exits without analysis.
"""
import os
for _key in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
    os.environ[_key] = '1'
import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timedelta
import fcntl
import json
import multiprocessing as mp
import sqlite3
import subprocess
import sys
import time
import traceback
from zoneinfo import ZoneInfo

import numpy as np
import common as c
import training

TZ = ZoneInfo('America/Los_Angeles')


def now():
    return datetime.now(TZ)


def quiet():
    t = now()
    return 360 <= t.hour*60+t.minute < 510


def finish_at(seconds):
    t = now()
    remaining = max(0., seconds)
    while remaining > 0:
        end = t.replace(hour=8, minute=30, second=0, microsecond=0)
        start = t.replace(hour=6, minute=0, second=0, microsecond=0)
        if start <= t < end:
            t = end
        elif t >= end:
            start += timedelta(days=1)
        gap = (start-t).total_seconds()
        if gap > 0:
            step = min(gap, remaining)
            t += timedelta(seconds=step); remaining -= step
    return t.isoformat()


def database():
    db = sqlite3.connect(c.WORK/'fits.sqlite')
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE IF NOT EXISTS fits (cut INT, draw INT, member INT, nrows INT, scores BLOB, metadata TEXT, completed TEXT, PRIMARY KEY(cut,draw,member))')
    db.execute('CREATE TABLE IF NOT EXISTS failures (cut INT, draw INT, member INT, error TEXT, completed TEXT)')
    db.commit()
    return db


def register():
    if (c.WORK/'manifest.json').exists():
        return c.check_hashes()
    preflight = json.loads((c.WORK/'preflight.json').read_text())
    assert preflight['status'] == 'passed'
    inputs = c.freeze()
    sys.path.insert(0, str(c.ROOT))
    from scripts.loop.ledgers import register_methodology_experiment
    gates = [dict(gate=1, description='Frozen hashes, exact control replay and allocation math pass'),
             dict(gate=2, description='Complete ensembles, past-only decisions, independent numerical and browser validation pass'),
             dict(gate=3, description='At least one primary policy improves CAGR with simultaneous 95 percent lower difference above zero versus both frozen controls'),
             dict(gate=4, description='Timestamped forward confirmation before production, not run in this historical study')]
    eid = register_methodology_experiment(
        experiment_name='Adaptive NN allocation and compound-return objective retraining',
        experiment_dir=str(c.EXP), prd_path=str(c.EXP/'PREREG.md'), author='codex',
        hypothesis_text='Forecast gaps may contain relative opportunity information discarded by a fixed eight name basket; sparse and dense allocation rules and allocation aligned neural training may improve compounded returns under strictly past only walk forward tuning.',
        gate_ladder=gates)
    manifest = dict(experiment_id=eid, registered_at=now().isoformat(), inputs=inputs,
                    prereg_sha256=c.digest(c.EXP/'PREREG.md'),
                    training_code={name:c.digest(c.CODE/name) for name in ['common.py', 'training.py', 'run.py', 'preflight.py']},
                    stage1=c.STAGE1, stage2=c.STAGE2, jobs=1800, phases=23400,
                    gates=gates, python=sys.executable, workers=14)
    c.atomic(c.WORK/'manifest.json', manifest)
    print(json.dumps(manifest, indent=2), flush=True)
    return manifest


def progress(db, status, inflight, begun, initial, stage):
    rows = db.execute('SELECT cut,metadata FROM fits').fetchall()
    completed = len(rows)
    errors = db.execute('SELECT COUNT(*) FROM failures').fetchone()[0]
    elapsed = time.monotonic()-begun
    speed = (completed-initial)/elapsed if completed > initial else None
    seconds = (1800-completed)/speed if speed else None
    counts = {str(cut):sum(row[0] == cut for row in rows) for cut in c.CUTS}
    p = dict(updated_at=now().isoformat(), status=status, stage=stage, pid=os.getpid(),
             completed_member_jobs=completed, total_member_jobs=1800,
             completed_training_phases=13*completed, total_training_phases=23400,
             failed_member_jobs=errors, inflight_member_jobs=inflight,
             completed_origins=sum(v == 90 for v in counts.values()), origin_counts=counts,
             session_seconds=elapsed, measured_member_jobs_per_hour=speed*3600 if speed else None,
             remaining_active_hours=seconds/3600 if seconds else None,
             estimated_finish=finish_at(seconds) if seconds else None,
             quiet_window='06:00-08:30 America/Los_Angeles',
             note='ETA is based on complete jobs in this session and changes with early stopping; no incomplete ensembles are results.')
    c.atomic(c.WORK/'progress.json', p)
    return p


def run(benchmark=False, resume=False):
    manifest = c.check_hashes()
    lock = (c.WORK/'runner.lock').open('a+')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    db = database()
    if db.execute('SELECT COUNT(*) FROM failures').fetchone()[0]:
        raise RuntimeError('Failure evidence exists; do not silently retry or mix changed code.')
    if (c.WORK/'STOP_REQUESTED').exists():
        raise RuntimeError('STOP_REQUESTED exists; no launch permitted.')
    oldpath = c.WORK/'progress.json'
    if oldpath.exists() and json.loads(oldpath.read_text())['status'] not in ['benchmark_complete', 'stopped'] and not resume:
        raise RuntimeError('Prior run exists; inspect it and use an explicitly authorized resume.')
    done = set(db.execute('SELECT cut,draw,member FROM fits').fetchall())
    jobs = [dict(cut=cut, draw=draw, member=member) for cut in c.CUTS for draw in c.DRAWS for member in range(30)]
    if benchmark:
        jobs = [dict(cut=[84, 204, 312][i%3], draw=c.DRAWS[i%3], member=i//3) for i in range(14)]
    pending = [j for j in jobs if (j['cut'], j['draw'], j['member']) not in done]
    data = c.arrays()
    begun, initial, last = time.monotonic(), len(done), 0.
    stage = 'representative_benchmark' if benchmark else 'objective_retraining'
    c.atomic(c.WORK/'launch.json', dict(pid=os.getpid(), started_at=now().isoformat(), stage=stage,
                                     workers=14, threads_per_worker=1, experiment_id=manifest['experiment_id']))
    fatal = None
    stopped = False
    with ProcessPoolExecutor(max_workers=14, mp_context=mp.get_context('spawn'),
                             initializer=training.initialize, initargs=(data,)) as pool:
        active = {}
        while pending or active:
            stopped = (c.WORK/'STOP_REQUESTED').exists()
            if stopped or fatal:
                pending.clear()
            while pending and len(active) < 14 and not quiet():
                j = pending.pop(0)
                active[pool.submit(training.fit, j)] = j
            if active:
                ready, _ = wait(active, timeout=5, return_when=FIRST_COMPLETED)
                for f in ready:
                    j = active.pop(f)
                    try:
                        result = f.result()
                        scores = result.pop('scores')
                        db.execute('INSERT INTO fits VALUES (?,?,?,?,?,?,?)',
                                   (j['cut'], j['draw'], j['member'], scores.shape[2], scores.tobytes(),
                                    json.dumps(dict(seed=result['seed'], **result['meta']), allow_nan=False), now().isoformat()))
                        db.commit()
                        print(json.dumps(dict(event='completed', **j, seconds=result['meta']['elapsed_seconds'])), flush=True)
                    except Exception:
                        fatal = traceback.format_exc()
                        db.execute('INSERT INTO failures VALUES (?,?,?,?,?)',
                                   (j['cut'], j['draw'], j['member'], fatal, now().isoformat()))
                        db.commit()
                        print(fatal, flush=True)
            else:
                time.sleep(5)
            if time.monotonic()-last >= 15:
                progress(db, 'failed_draining' if fatal else 'stopping' if stopped else 'quiet_pause' if quiet() else 'running',
                         len(active), begun, initial, stage)
                last = time.monotonic()
    final = 'failed' if fatal else 'stopped' if stopped else 'benchmark_complete' if benchmark else 'awaiting_analysis'
    p = progress(db, final, 0, begun, initial, stage)
    if benchmark and not fatal and not stopped:
        c.atomic(c.WORK/'benchmark.json', p)
    if final == 'awaiting_analysis':
        assert p['completed_member_jobs'] == 1800
        c.atomic(c.WORK/'needs_analysis.json', p)
    db.close()
    print(json.dumps(p, indent=2), flush=True)
    if fatal:
        raise RuntimeError('Training failed; see failures table and runner.log')


def launch():
    c.check_hashes()
    with (c.WORK/'runner.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with (c.WORK/'runner.log').open('a') as log:
        p = subprocess.Popen([sys.executable, '-u', str(c.CODE/'run.py'), 'run'],
                             stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                             cwd=str(c.ROOT))
    time.sleep(3)
    if p.poll() is not None:
        raise RuntimeError('Detached runner exited; inspect runner.log')
    print(json.dumps(dict(pid=p.pid, log=str(c.WORK/'runner.log'))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['register', 'benchmark', 'run', 'launch'])
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    if args.command == 'register': register()
    elif args.command == 'launch': launch()
    else: run(benchmark=args.command == 'benchmark', resume=args.resume)
