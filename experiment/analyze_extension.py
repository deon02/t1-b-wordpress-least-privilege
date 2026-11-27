"""Recompute the extension findings from released grants, feature outcomes and traces."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent;R=ROOT/'results'
def load(name):return json.loads((R/name).read_text())
def main():
    from analyze import ci
    timing_rows=[]
    for n in range(1,6):
        m=load(f'extension-load-refined-{n}.json')['metrics']
        timing_rows.append({'repetition':n,'median_ms':m['http_req_duration']['med'],'p95_ms':m['http_req_duration']['p(95)'],
            'requests_per_second':m['http_reqs']['rate'],'requests':m['http_reqs']['count'],'failure_rate':m['http_req_failed']['value']})
    timing={'rows':timing_rows,**{k:ci([x[k] for x in timing_rows]) for k in ['median_ms','p95_ms','requests_per_second']},
         'method':'Five later runs, descriptive only; a larger fixture dataset and separate batch prevent a causal comparison with earlier baseline timings.'}
    (R/'refined-performance.json').write_text(json.dumps(timing,indent=2)+'\n')
    base=load('privilege-analysis.json');trained={tuple(x) for x in load('observed-policy.json')['units']}
    refined={tuple(x) for x in load('refined-policy.json')['units']}
    config={}
    for label in ['baseline','runtime','observed','refined']:
        granted={tuple(x) for x in base[label]['G']} if label in base else trained if label=='observed' else refined
        attempted=set()
        for p in R.glob(f'extension-trace-*-{label}-*.jsonl'):
            if 'discovery' in p.name:continue
            for line in p.read_text().splitlines():attempted.update(tuple(x) for x in json.loads(line)['privilege_units'])
        if label in ['baseline','runtime']:attempted.update(tuple(x) for x in base[label]['E'])
        core=[load(p.name) for p in R.glob(f'extension-functional-{label}-*.json')]
        extra=[load(f'challenge-validation-{label}-{n}.json') for n in range(1,4)]
        config[label]={'G':sorted(granted),'attempted_units':sorted(attempted),
             'granted_units':len(granted),'missing_attempted_units':sorted(attempted-granted),
             'unused_granted_units':sorted(granted-attempted),'pgr_expanded':len(granted-attempted)/len(granted),
             'core_passed':sum(x['passed'] for x in core),'core_total':sum(x['total'] for x in core),
             'challenge_passed':sum(x['passed'] for x in extra),'challenge_total':sum(x['total'] for x in extra),
             'interpretation':'Attempted queries include denials; treat as exercised successful workload only when all feature checks pass.'}
    failures=[x for x in load('challenge-discovery-observed-1.json')['results'] if not x['pass']]
    matrix=load('capability-matrix.json')['rows']
    result={'configurations':config,'discovery_failures':failures,
            'additional_units':sorted(refined-trained),'units_recovered_after_challenge':len(refined-trained),
            'net_units_removed_vs_broad':48-len(refined),
            'capability_counts':{label:{'allowed':sum(x['allowed'] for x in matrix if x['configuration']==label),'total':9} for label in config}}
    assert len(trained)==37 and len(refined)==45
    assert len(failures)==8
    assert config['refined']['core_passed']==69 and config['refined']['challenge_passed']==39
    assert not config['refined']['missing_attempted_units']
    (R/'extension-analysis.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Trace-derived policy:',config['observed']['challenge_passed'],'/',config['observed']['challenge_total'],'challenge checks')
    print('Repaired policy:',config['refined']['core_passed']+config['refined']['challenge_passed'],'/108 checks; granted units',len(refined))
    print('Required observed units:',len(config['refined']['attempted_units']))
if __name__=='__main__':main()
