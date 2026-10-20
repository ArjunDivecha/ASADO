"""Register and execute the frozen corrected comparison."""
import argparse
import json
import sys
import matched as m


def register():
    if (m.WORK/'manifest.json').exists():return m.check()
    p=json.loads((m.WORK/'preflight.json').read_text());assert p['status']=='passed'
    sys.path.insert(0,str(m.ROOT))
    from scripts.loop.ledgers import register_methodology_experiment
    gates=[dict(gate=1,description='Complete frozen cached fits, reference replay, member-scale invariance and common holding-rule checks pass'),
           dict(gate=2,description='Independent continuous state/choice/return/aggregation/bootstrap audit and desktop/mobile report validation pass'),
           dict(gate=3,description='Primary fresh policy has positive simultaneous 95 percent lower CAGR-gap bounds versus both matched fresh controls; report original buffered comparisons separately'),
           dict(gate=4,description='Timestamped forward confirmation before production, not run in this historical amendment')]
    eid=register_methodology_experiment(
        experiment_name='Corrected NN adaptive allocation: matched holding rules and normalized member ensembles',
        experiment_dir=str(m.EXP),prd_path=str(m.EXP/'PREREG.md'),author='codex',
        hypothesis_text='Adaptive allocation and direct compound return learning may improve country portfolio growth when member score scales and holding rules are matched, with every annual model allocation choice restricted to earlier out of sample returns.',
        gate_ladder=gates)
    manifest=dict(experiment_id=eid,parent_id='M_20261019_002',registered_at=m.timestamp(),
                  prereg_sha256=m.c.digest(m.EXP/'PREREG.md'),members_sha256=m.c.digest(m.WORK/'members.sqlite'),
                  parent_manifest_sha256=m.c.digest(m.PARENT/'manifest.json'),
                  code_hashes={n:m.c.digest(m.CODE/n) for n in ['matched.py','preflight.py','manage.py']},
                  gates=gates,inherited_training_phases=23400,new_training_phases=0)
    m.c.atomic(m.WORK/'manifest.json',manifest)
    print(json.dumps(manifest,indent=2));return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['register','run'])
    args=parser.parse_args()
    if args.command=='register':register()
    else:m.run()
