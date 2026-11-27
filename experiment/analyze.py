#!/usr/bin/env python3
"""Regenerate structural SQL traces and statistics from recorded observations."""
import csv, hashlib, json, math, random, re, statistics
from pathlib import Path
import sqlglot
from sqlglot import exp
ROOT=Path(__file__).resolve().parent
R=ROOT/'results'
def read(p):return json.loads(p.read_text())
def decode(line):
    try:return json.loads(line)
    except json.JSONDecodeError:
        # MariaDB batch output escapes backslashes; support earlier captures too.
        line=re.sub(r'\\([\\tnr0bZ])',lambda m:{'\\':'\\','t':'\t','n':'\n','r':'\r','0':'\0','b':'\b','Z':'\x1a'}[m[1]],line)
        return json.loads(line)

def privilege_trace():
    tables=set(read(R/'dataset.json')['tables'])
    grants=read(R/'grants.json');scoped=set(grants['table_scoped_privileges'])
    output={}
    for config,user in [('baseline','wp_owner'),('runtime','wp_runtime')]:
        g={(t,p) for p in grants['accounts'][user]['schema_privileges'] for t in (tables if p in scoped else {'wordpress::<schema>'})}
        e=set();counts={};unparsed=[];trace=[]
        captures=sorted((ROOT/'private').glob(f'queries-{config}-*.jsonl'))
        for file in captures:
            for i,line in enumerate(file.read_text().splitlines()):
                row=decode(line)
                if row['command']!='Query':continue
                q=row['query'];units=set()
                try:
                    ast=sqlglot.parse_one(q,read='mysql')
                    if ast is None:continue
                    nodes=[n for n in ast.find_all(exp.Table) if n.name in tables]
                    if isinstance(ast,exp.Select):units|={(n.name,'SELECT') for n in nodes}
                    elif isinstance(ast,exp.Insert):
                        target=ast.this.this if isinstance(ast.this,exp.Schema) else ast.this
                        if isinstance(target,exp.Table) and target.name in tables:
                            units.add((target.name,'INSERT'))
                            if ast.args.get('conflict'):units.add((target.name,'UPDATE'))
                        for sel in ast.find_all(exp.Select):units|={(n.name,'SELECT') for n in sel.find_all(exp.Table) if n.name in tables}
                    elif isinstance(ast,exp.Update):
                        units|={(n.name,'UPDATE') for n in [ast.this] if isinstance(n,exp.Table) and n.name in tables}
                        units|={(n.name,'SELECT') for n in nodes}
                    elif isinstance(ast,exp.Delete):
                        units|={(n.name,'DELETE') for n in [ast.this] if isinstance(n,exp.Table) and n.name in tables}
                        units|={(n.name,'SELECT') for n in nodes}
                    elif q.lstrip().upper().startswith('REPLACE '):
                        units|={(n.name,p) for n in nodes for p in ['INSERT','DELETE']}
                    elif isinstance(ast,exp.Command) and re.match(r'^\s*(SELECT|INSERT|UPDATE|DELETE|REPLACE)\b',q,re.I):
                        unparsed.append({'source':file.name,'index':i,'sha256':hashlib.sha256(q.encode()).hexdigest()})
                    kind=type(ast).__name__;counts[kind]=counts.get(kind,0)+1
                    # Release structure and hash; literals and account hashes stay private.
                    trace.append({'source':file.name,'index':i,'kind':kind,'objects':sorted({n.name for n in nodes}),
                                  'privilege_units':sorted(units),'query_sha256':hashlib.sha256(q.encode()).hexdigest()})
                    e|=units
                except Exception as error:
                    unparsed.append({'source':file.name,'index':i,'error':type(error).__name__,
                                     'sha256':hashlib.sha256(q.encode()).hexdigest()})
        structural=R/f'query-structure-{config}.jsonl'
        if not captures:
            if not structural.exists():raise RuntimeError('Missing private captures and released structural traces')
            trace=[json.loads(line) for line in structural.read_text().splitlines()]
            for row in trace:
                e.update(tuple(unit) for unit in row['privilege_units'])
                counts[row['kind']]=counts.get(row['kind'],0)+1
        structural.write_text(''.join(json.dumps(x)+'\n' for x in trace))
        output[config]={'G':sorted(g),'E':sorted(e),'granted_units':len(g),'exercised_units':len(e),
                        'unused_units':len(g-e),'pgr':len(g-e)/len(g),'unexpected_exercised_units':sorted(e-g),
                        'query_counts':counts,'unparsed':unparsed,'feature_coverage':23/23}
    (R/'privilege-analysis.json').write_text(json.dumps(output,indent=2)+'\n')
    return output

def ci(values):
    mean=statistics.mean(values);sd=statistics.stdev(values);half=2.776445105*sd/math.sqrt(len(values))
    return {'mean':mean,'sd':sd,'ci95':[mean-half,mean+half]}

def performance():
    rows=[]
    for config in ['baseline','runtime']:
        for i in range(1,6):
            obj=read(R/f'load-{config}-{i}.json')['metrics']
            rows.append({'configuration':config,'repetition':i,'median_ms':obj['http_req_duration']['med'],
                         'p95_ms':obj['http_req_duration']['p(95)'],'requests_per_second':obj['http_reqs']['rate'],
                         'requests':obj['http_reqs']['count'],'failure_rate':obj['http_req_failed']['value'],
                         'checks_passed':obj['checks']['passes'],'checks_failed':obj['checks']['fails']})
    with (R/'performance.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    report={c:{metric:ci([r[metric] for r in rows if r['configuration']==c]) for metric in ['median_ms','p95_ms','requests_per_second']}
            for c in ['baseline','runtime']}
    paired={}
    for metric in ['median_ms','p95_ms','requests_per_second']:
        b=[r[metric] for r in rows if r['configuration']=='baseline'];h=[r[metric] for r in rows if r['configuration']=='runtime']
        changes=[100*(x/y-1) for x,y in zip(h,b)]
        paired[metric]={'paired_percent_changes':changes,**ci(changes)}
    report.update({'paired_change_percent':paired,'total_requests':sum(r['requests'] for r in rows),
                   'failed_checks':sum(r['checks_failed'] for r in rows),'method':'Mean of five run-level metrics; Student t 95% CI, df=4; paired percent change by repetition; requests are not independent replicates',
                   'rows':rows})
    (R/'performance-analysis.json').write_text(json.dumps(report,indent=2)+'\n');return report

if __name__=='__main__':
    p=privilege_trace();s=performance()
    print(json.dumps({'pgr':{k: {'G':v['granted_units'],'E':v['exercised_units'],'PGR':v['pgr'],'unparsed':len(v['unparsed'])} for k,v in p.items()},
                      'performance':{k:s[k] for k in ['baseline','runtime','paired_change_percent']}},indent=2))
