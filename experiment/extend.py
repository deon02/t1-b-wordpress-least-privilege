#!/usr/bin/env python3
"""A bounded generalisation test for a trace-derived table-level policy."""
import argparse,datetime,hashlib,io,json,re,secrets,tarfile,zipfile
from pathlib import Path
from run import ROOT,PRIVATE,RESULTS,ENV,envs,K6_IMAGE,cmd,dc,sql,save,restore,ensure_baseline_core,switch,functional,php

USERS={'baseline':'wp_owner','runtime':'wp_runtime','observed':'wp_observed','refined':'wp_refined'}
def begin_trace():
    sql("SET GLOBAL general_log=OFF;SET GLOBAL log_output='TABLE';TRUNCATE TABLE mysql.general_log;SET GLOBAL general_log=ON;")

def finish_trace(label,name):
    from analyze import decode,infer_query
    sql('SET GLOBAL general_log=OFF;')
    user=USERS[label]
    raw=sql("SELECT JSON_OBJECT('command',command_type,'query',argument) FROM mysql.general_log WHERE user_host LIKE '"+user+"[%';").stdout.decode()
    (PRIVATE/(name+'.jsonl')).write_text(raw)
    tables=set(json.loads((RESULTS/'dataset.json').read_text())['tables']);records=[]
    for i,line in enumerate(raw.splitlines()):
        row=decode(line)
        if row['command']!='Query':continue
        kind,units,objects,unmapped=infer_query(row['query'],tables)
        if kind is None:continue
        assert not unmapped
        records.append({'index':i,'kind':kind,'objects':objects,'privilege_units':sorted(units),
                        'query_sha256':hashlib.sha256(row['query'].encode()).hexdigest()})
    (RESULTS/(name+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in records))
def reset():
    sql('DROP DATABASE wordpress; CREATE DATABASE wordpress CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;')
    sql('USE wordpress;\n'+(PRIVATE/'challenge-dataset.sql').read_text())

def create_account(label,units):
    user=USERS[label];key=label.upper()+'_PASSWORD'
    if key not in envs:
        envs[key]=secrets.token_hex(20)
        with ENV.open('a') as f:f.write(key+'='+envs[key]+'\n')
    sql(f"CREATE USER IF NOT EXISTS '{user}'@'%' IDENTIFIED BY '{envs[key]}'; REVOKE ALL PRIVILEGES, GRANT OPTION FROM '{user}'@'%';")
    grants='\n'.join(f"GRANT {p} ON wordpress.`{t}` TO '{user}'@'%';" for t,p in sorted(units))
    sql(grants)
    (ROOT/'sql'/('003_observed_policy.sql' if label=='observed' else '004_refined_policy.sql')).write_text(
        f"-- {label} table policy; provision credentials privately before executing.\n"+grants+'\n')
    observed=sql("SELECT JSON_ARRAY(TABLE_NAME,PRIVILEGE_TYPE) FROM information_schema.TABLE_PRIVILEGES WHERE GRANTEE=CONCAT(CHAR(39),'"+user+"',CHAR(39),'@',CHAR(39),'%',CHAR(39)) ORDER BY TABLE_NAME,PRIVILEGE_TYPE;").stdout.decode()
    effective=[json.loads(x) for x in observed.splitlines()]
    assert {tuple(x) for x in effective}==set(units)
    return effective

def challenge(label,rep,phase='validation'):
    reset();identity=switch(label)
    payload={'mode':'run','fixture':json.loads((PRIVATE/'challenge-fixtures.json').read_text())}
    begin_trace()
    try:p=dc('exec','-T','wordpress','php','/opt/t1b/challenge.php',data=json.dumps(payload).encode(),account=label)
    finally:finish_trace(label,f'extension-trace-challenge-{phase}-{label}-{rep}')
    obj=json.loads(p.stdout);save(f'challenge-{phase}-{label}-{rep}.json',obj)
    return obj

def capture_core(label,rep):
    reset();switch(label)
    begin_trace()
    try:obj=functional(envs['ADMIN_PASSWORD'],RESULTS/f'extension-functional-{label}-{rep}.json',False)
    finally:finish_trace(label,f'extension-trace-core-{label}-{rep}')
    assert obj['passed']==23
    return obj

def study():
    ensure_baseline_core();restore();switch('baseline')
    payload={'mode':'seed','password':envs['ADMIN_PASSWORD']}
    fixtures=json.loads(dc('exec','-T','wordpress','php','/opt/t1b/challenge.php',data=json.dumps(payload).encode(),account='baseline').stdout)
    (PRIVATE/'challenge-fixtures.json').write_text(json.dumps(fixtures))
    dump=dc('exec','-T','db','sh','-c','MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb-dump -uroot --single-transaction --skip-comments wordpress',account='baseline').stdout
    (PRIVATE/'challenge-dataset.sql').write_bytes(dump)
    training=json.loads((RESULTS/'privilege-analysis.json').read_text())['runtime']['E']
    units={tuple(x) for x in training};frozen=create_account('observed',units)
    provenance={'derived_from':'union of original five runtime functional traces only','units':frozen,
       'frozen_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
       'source_sha256':hashlib.sha256((RESULTS/'query-structure-runtime.jsonl').read_bytes()).hexdigest(),
       'design':'Challenge designed after inspecting training gaps, by the same author; not random or blind. No challenge results used in the initial policy.'}
    save('observed-policy.json',provenance)
    print(f'Frozen observed policy: {len(units)} table privilege units',flush=True)
    core=capture_core('observed',1)
    initial=challenge('observed',1,'discovery')
    additions=set()
    for result in initial['results']:
        error=result['db_error']
        match=re.search(r"(SELECT|INSERT|UPDATE|DELETE) command denied .*?for table (?:[`']?wordpress[`']?\.)?[`']?(wp_\w+)",error,re.I)
        if match:additions.add((match.group(2),match.group(1).upper()))
        if not result['pass'] and not match:raise RuntimeError('A challenge failure was not attributable to a parsed missing privilege: '+result['feature'])
    assert additions and not additions&units
    refined=create_account('refined',units|additions)
    save('refined-policy.json',{'units':refined,'added_after_challenge':sorted(additions),
        'original_units':len(units),'final_units':len(refined),'note':'A repair for tested operations, not a proved minimal policy'})
    print(f'Challenge: {initial["passed"]}/{initial["total"]}; add {len(additions)} verified missing privilege units',flush=True)
    repeats=[]
    for rep in range(1,4):
        for label in ['baseline','runtime','observed','refined']:
            c=challenge(label,rep)
            if label!='observed':assert c['passed']==13
            repeats.append({'configuration':label,'repetition':rep,'passed':c['passed'],'total':c['total']})
        capture_core('refined',rep)
        print(f'Challenge validation repetition {rep}/3 complete',flush=True)
    save('challenge-summary.json',{'original_core_checks':23,'extra_challenge_checks':13,
         'observed_core_passed':core['passed'],'validation':repeats,
         'added_units':sorted(additions),'observed_units':len(units),'refined_units':len(refined),
         'scope':'Core uses browser/REST; challenge uses actual WordPress metadata and taxonomy PHP APIs through CLI, with stored-value assertions.'})
    capabilities(fixtures)
    reset();switch('refined')

def capabilities(fixture=None):
    fixture=fixture or json.loads((PRIVATE/'challenge-fixtures.json').read_text())
    probes=[
      ('read_post','content',f'SELECT post_title FROM wordpress.wp_posts WHERE ID={fixture["post"]};'),
      ('modify_post','content',f"UPDATE wordpress.wp_posts SET post_content='Synthetic integrity probe' WHERE ID={fixture['post']};"),
      ('delete_comment','content',f'DELETE FROM wordpress.wp_comments WHERE comment_ID={fixture["comment"]};'),
      ('modify_user_record','account data',f"UPDATE wordpress.wp_users SET display_name='Changed canary' WHERE ID={fixture['user']};"),
      ('modify_user_metadata','account data',f"UPDATE wordpress.wp_usermeta SET meta_value='Changed canary' WHERE user_id={fixture['user']} AND meta_key='t1b_canary';"),
      ('insert_legacy_link','unused operation',"INSERT INTO wordpress.wp_links(link_url,link_name,link_notes) VALUES ('https://example.invalid','Synthetic capability probe','');"),
      ('create_table','schema','CREATE TABLE wordpress.wp_t1b_probe(id bigint);'),
      ('alter_table','schema','ALTER TABLE wordpress.wp_t1b_probe ADD COLUMN note int;'),
      ('drop_table','schema','DROP TABLE wordpress.wp_t1b_probe;')]
    rows=[]
    for label,user in USERS.items():
        reset();sql('CREATE TABLE wordpress.wp_t1b_probe(id bigint);')
        for name,category,statement in probes:
            if name=='create_table':sql('DROP TABLE IF EXISTS wordpress.wp_t1b_probe;')
            if name=='alter_table':sql('CREATE TABLE IF NOT EXISTS wordpress.wp_t1b_probe(id bigint);')
            p=sql(statement,user,False)
            if p.returncode:assert 'ERROR 1142' in p.stderr.decode(), 'Probe failed for a reason other than permission denial'
            rows.append({'configuration':label,'operation':name,'category':category,'allowed':p.returncode==0,
                         'exit_code':p.returncode,'statement':statement,'error':p.stderr.decode().strip()})
        print(f'Capability probes complete: {label}',flush=True)
    save('capability-matrix.json',{'rows':rows,'note':'Direct benign SQL on synthetic fixtures, not exploit execution or an estimate of real attack success; DML can still change content and account data.'})

def timing():
    ensure_baseline_core()
    rows=[]
    for rep in range(1,6):
        reset();switch('refined')
        # Match the earlier bootstrap sequence; retain its documented redirect limitation.
        dc('exec','-T','wordpress','php','-r','for($i=0;$i<8;$i++){file_get_contents("http://localhost/?p=4");}',account='refined')
        target=f'extension-load-refined-{rep}'
        k=cmd(['docker','run','--rm','--network','t1b-research_default','-v',str(ROOT/'workload')+':/work:ro',
            '-v',str(RESULTS)+':/results',K6_IMAGE,'run','--quiet','--summary-export','/results/'+target+'.json',
            '--out','json=/results/'+target+'.jsonl','/work/load.js'],check=False)
        (RESULTS/(target+'.txt')).write_bytes(k.stdout+k.stderr)
        assert k.returncode==0
        m=json.loads((RESULTS/(target+'.json')).read_text())['metrics']
        rows.append({'repetition':rep,'median_ms':m['http_req_duration']['med'],'p95_ms':m['http_req_duration']['p(95)'],
                     'requests_per_second':m['http_reqs']['rate'],'requests':m['http_reqs']['count'],'failure_rate':m['http_req_failed']['value']})
        print(f'Refined policy timing {rep}/5 complete',flush=True)
    from analyze import ci
    save('refined-performance.json',{'rows':rows,**{k:ci([x[k] for x in rows]) for k in ['median_ms','p95_ms','requests_per_second']},
         'method':'Five later runs, descriptive only; a larger fixture dataset and separate batch prevent a causal comparison with earlier baseline timings.'})
    reset();switch('refined')

def upgrade():
    reset();switch('baseline')
    checksum=json.loads((PRIVATE/'wordpress-6.9-checksums.json').read_text())['checksums']
    buf=io.BytesIO();verified=0
    with zipfile.ZipFile(PRIVATE/'wordpress-6.9.zip') as z,tarfile.open(fileobj=buf,mode='w') as tar:
        for name in z.namelist():
            if name.endswith('/') or not name.startswith('wordpress/'):continue
            rel=name[len('wordpress/'):]
            if rel.startswith('wp-content/') or '..' in Path(rel).parts:continue
            data=z.read(name)
            if rel in checksum:assert hashlib.md5(data).hexdigest()==checksum[rel];verified+=1
            info=tarfile.TarInfo(rel);info.size=len(data);info.mode=0o644;tar.addfile(info,io.BytesIO(data))
    dc('exec','-T','wordpress','tar','-xf','-','-C','/var/www/html',data=buf.getvalue(),account='baseline')
    result=json.loads(php('define("WP_INSTALLING",true);require "/var/www/html/wp-load.php";require_once ABSPATH."wp-admin/includes/upgrade.php";wp_upgrade();echo json_encode(["version"=>$wp_version,"schema"=>get_option("db_version"),"expected_schema"=>$wp_db_version,"error"=>$wpdb->last_error]);','baseline'))
    identity=switch('refined')
    c=functional(envs['ADMIN_PASSWORD'],RESULTS/'extension-after-upgrade-core.json',False)
    payload={'mode':'run','fixture':json.loads((PRIVATE/'challenge-fixtures.json').read_text())}
    extra=json.loads(dc('exec','-T','wordpress','php','/opt/t1b/challenge.php',data=json.dumps(payload).encode(),account='refined').stdout)
    save('extension-after-upgrade-challenge.json',extra)
    assert c['passed']==23 and extra['passed']==13 and result['schema']==str(result['expected_schema']) and not result['error']
    save('refined-upgrade.json',{'core_upgrade':result,'identity':identity,'verified_checksums':verified,'core_passed':c['passed'],'challenge_passed':extra['passed'],'total':36})
    print('Refined policy after actual 6.9 upgrade: 36/36',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['study','timing','upgrade','capabilities']);a=p.parse_args()
    {'study':study,'timing':timing,'upgrade':upgrade,'capabilities':capabilities}[a.phase]()
