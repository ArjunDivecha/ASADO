"""Registered local NN comparison runner, frozen inputs and own SQLite cache.

Input/output contracts: common.py and PREREG.md. No production writes except
explicit front-door methodology registration in --register. Version1,2026-10-19.
"""
import os
for key in ['OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
    os.environ[key] = '1'
import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timedelta
import fcntl
import json
import multiprocessing
import sqlite3
import sys
import time
import traceback
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import common as c
import training


def now():
    return datetime.now(ZoneInfo('America/Los_Angeles'))


def finish_time(seconds):
    at = now()
    while seconds > 0:
        quiet = at.replace(hour=6, minute=0, second=0, microsecond=0)
        end = quiet+timedelta(hours=2.5)
        if quiet <= at < end:
            at = end
            continue
        if at >= end:
            quiet += timedelta(days=1)
        available = (quiet-at).total_seconds()
        if seconds <= available:
            return (at+timedelta(seconds=seconds)).isoformat()
        seconds -= available
        at = quiet
    return at.isoformat()


def register():
    assert (c.WORK/'preflight.json').exists()
    path = c.WORK/'manifest.json'
    if path.exists():
        print(json.dumps(c.check_hashes(), indent=2))
        return
    inputs = c.prepare()
    sys.path.insert(0, str(c.ROOT))
    from scripts.loop.ledgers import register_methodology_experiment
    eid = register_methodology_experiment(
        experiment_name='nn_v6d_controlled_cadence_and_weights', experiment_dir=str(c.ARCHIVE),
        hypothesis_text='Stable validation membership and shared date-indexed fitted neural networks isolate whether more frequent estimation captures changing cross-country relationships; rank-based stopping and fixed alternative weights may capture incremental gross return on corrected v6d inputs.',
        gate_ladder=[dict(gate=1, description='Frozen v6d provenance and full canonical reproduction'),
                     dict(gate=2, description='Chronology, shared-model identity, warm ancestry, full accounting and independent report audit'),
                     dict(gate=3, description='Preregistered 77-comparison simultaneous inference and draw/era robustness'),
                     dict(gate=4, description='Timestamped forward confirmation before promotion; not run')],
        prd_path=str(c.ARCHIVE/'PREREG.md'), author='codex')
    manifest = dict(registration=eid, registered_at=now().isoformat(), inputs=inputs,
                    prereg_sha256=c.digest(c.ARCHIVE/'PREREG.md'),
                    training_code={n:c.digest(c.CODE/n) for n in ['common.py','training.py','preflight.py','run.py']},
                    workers=14, total_new_fits=c.TOTAL, quiet_window='06:00-08:30 America/Los_Angeles')
    c.atomic(path, manifest)
    print(json.dumps(manifest, indent=2))


class Runner:
    def __init__(self):
        self.manifest = c.check_hashes()
        self.data = c.arrays()
        self.db = sqlite3.connect(c.WORK/'fits.sqlite')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('CREATE TABLE IF NOT EXISTS fits(mode TEXT,cut INT,draw INT,member INT,nrows INT,pred BLOB,meta TEXT,PRIMARY KEY(mode,cut,draw,member))')
        self.done = self.db.execute('SELECT COUNT(*) FROM fits').fetchone()[0]
        self.initial = self.done
        self.start = time.monotonic()
        self.last = 0.
        self.stage = 'initializing'
        self.current_cut = None
        self.pool = ProcessPoolExecutor(max_workers=14, mp_context=multiprocessing.get_context('spawn'),
                                        initializer=training.initialize, initargs=(self.data[:4],))
        (c.WORK/'states').mkdir(exist_ok=True)

    def status(self, state='running', force=False):
        if not force and time.monotonic()-self.last < 15:
            return
        self.db.commit()
        elapsed = time.monotonic()-self.start
        rate = (self.done-self.initial)/max(elapsed,1)
        counts = dict(self.db.execute('SELECT mode,COUNT(*) FROM fits GROUP BY mode'))
        obj = dict(status=state, stage=self.stage, completed_fits=self.done, failed_fits=0,
                   counts=counts,total_new_fits=c.TOTAL, fits_per_second=rate, elapsed_s=elapsed,
                   current_origin=str(self.data[3][self.current_cut].date()) if self.current_cut is not None else None,
                   estimated_finish=finish_time((c.TOTAL-self.done)/rate) if rate>0 else None,
                   eta_note='Observed fit throughput; rank stopping and warm fits may have different duration.',
                   updated_at=now().isoformat(), pid=os.getpid(), registration=self.manifest['registration'])
        c.atomic(c.WORK/'progress.json',obj)
        print(json.dumps(obj), flush=True)
        self.last = time.monotonic()

    def run_jobs(self, jobs):
        have = set(self.db.execute('SELECT mode,cut,draw,member FROM fits'))
        jobs = iter(j for j in jobs if (j['mode'],j['cut'],j['draw'],j['member']) not in have)
        active = {}; exhausted=False
        while active or not exhausted:
            if (c.WORK/'STOP_REQUESTED').exists():
                raise InterruptedError('STOP_REQUESTED')
            quiet = 360 <= now().hour*60+now().minute < 510
            while not exhausted and len(active)<28 and not quiet:
                try:
                    j = next(jobs)
                except StopIteration:
                    exhausted=True
                    break
                self.current_cut=j['cut']
                if j['mode']=='warm':
                    parent = c.WORK/'states'/f"{j['draw']}_{j['member']}_{j['cut']-1}.npz"
                    assert parent.exists(), str(parent)
                    j['initial_state']=str(parent);j['parent_sha256']=c.digest(parent)
                active[self.pool.submit(training.worker,j)] = j
            if not active:
                if quiet and not exhausted:
                    self.status('quiet_window',True);time.sleep(15)
                    continue
                break
            completed,_ = wait(active,timeout=1,return_when=FIRST_COMPLETED)
            for f in completed:
                j = active.pop(f)
                pred,meta,state = f.result()
                assert pred.shape == (min(12,320-j['cut']),34) and np.isfinite(pred).all()
                if state is not None:
                    dest = c.WORK/'states'/f"{j['draw']}_{j['member']}_{j['cut']}.npz"
                    tmp = dest.with_suffix('.tmp.npz')
                    np.savez_compressed(tmp,**state);tmp.replace(dest)
                    meta['state_sha256']=c.digest(dest)
                self.db.execute('INSERT INTO fits VALUES(?,?,?,?,?,?,?)',
                    (j['mode'],j['cut'],j['draw'],j['member'],len(pred),pred.tobytes(),json.dumps(meta)))
                self.done+=1
            self.status()
        self.db.commit();self.status(force=True)

    def jobs(self,mode,cuts):
        for cut in cuts:
            for draw in c.DRAWS:
                for member in range(30):
                    yield c.job(mode,cut,draw,member,self.data[3])

    def baseline(self):
        self.stage='canonical_v6d_reproduction'
        self.run_jobs(self.jobs('canonical',range(60,320,12)))
        data=self.data;dates,countries=data[3:5]
        control=c.control_scores(dates,countries)
        reproduced=np.full_like(control,np.nan)
        for cut in range(60,320,12):
            for di,d in enumerate(c.DRAWS):
                rows=list(self.db.execute('SELECT nrows,pred FROM fits WHERE mode=? AND cut=? AND draw=? ORDER BY member',('canonical',cut,d)))
                assert len(rows)==30
                vals=[np.frombuffer(blob,np.float32).reshape(n,34) for n,blob in rows]
                reproduced[di,cut:cut+len(vals[0])]=np.mean(vals,axis=0)
        diff=float(np.nanmax(np.abs(control-reproduced)))
        assert diff<1e-5, f'Canonical reproduction score difference {diff}'
        pooled=np.mean(reproduced,axis=0)
        old=np.nanmean(control,axis=0)
        panel=data[6]
        mi=dates.get_indexer(panel.date);ci=pd.Index(countries).get_indexer(panel.country)
        frames=[]
        for scores in [pooled,old]:
            p=panel[['date','country','fwd_ret','fwd_excess','bench_ret']].copy()
            p['score']=scores[mi,ci]
            frames.append(c.basket_engine()(p[p.date>=dates[60]],8,16))
        gap=float(np.max(np.abs(frames[0].excess-frames[1].excess)))
        assert gap<1e-12
        annual=float(frames[0].excess.mean()*1200)
        expected=json.loads((c.FROZEN/'v6d_summary.json').read_text())['excess_ann_pct']
        assert abs(annual-expected)<1e-10
        c.atomic(c.WORK/'baseline_validation.json',dict(passed=3,max_score_difference=diff,
                  max_return_difference=gap,active_ann_pct=annual,months=260,completed_fits=1980))

    def full(self):
        self.baseline()
        for mode in ['soft','rank']:
            self.stage=f'{mode}_monthly_bank'
            self.run_jobs(self.jobs(mode,range(60,320)))
        self.stage='warm_monthly_chains'
        for cut in range(61,320):
            self.run_jobs(self.jobs('warm',[cut]))
        assert self.done==c.TOTAL
        c.check_hashes()
        self.stage='training_complete'
        self.status('awaiting_analysis',True)
        c.atomic(c.WORK/'needs_analysis.json',dict(completed_at=now().isoformat(),fits=self.done))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--register',action='store_true');ap.add_argument('--baseline-only',action='store_true')
    args=ap.parse_args()
    if args.register:
        register();return
    with (c.WORK/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        runner=Runner()
        try:
            if args.baseline_only:
                runner.baseline();runner.status('baseline_validated',True)
            else:
                runner.full()
        except BaseException as e:
            c.atomic(c.WORK/'failure.json',dict(error=str(e),traceback=traceback.format_exc(),time=now().isoformat()))
            runner.status('stopped' if isinstance(e,InterruptedError) else 'error',True)
            raise
        finally:
            runner.pool.shutdown(wait=True,cancel_futures=True)
            runner.db.close()


if __name__=='__main__':
    main()
