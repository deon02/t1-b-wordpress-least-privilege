#!/usr/bin/env python3
"""Isolated local research runner. Original t1-wordpress-lab is never mutated."""
import argparse, datetime, hashlib, json, os, platform, secrets, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
K6_IMAGE='grafana/k6@sha256:1f40432b1cbe7234e977f96c362c9bc550a2d2b583d014dd8669fe40d3e9e755'
os.chdir(ROOT)
sys.path.insert(0,str(ROOT/'workload'))
from functional import run as functional
PRIVATE=ROOT/'private';RESULTS=ROOT/'results'
PRIVATE.mkdir(exist_ok=True,mode=0o700);RESULTS.mkdir(exist_ok=True)
ENV=PRIVATE/'lab.env'
if not ENV.exists():
    ENV.write_text(''.join(f'{k}={secrets.token_hex(20)}\n' for k in ['ROOT_PASSWORD','OWNER_PASSWORD','RUNTIME_PASSWORD','ADMIN_PASSWORD']))
    ENV.chmod(0o600)
envs=dict(line.split('=',1) for line in ENV.read_text().splitlines())

def cmd(args, data=None, env=None, check=True):
    p=subprocess.run(args,input=data,capture_output=True,env=env)
    if check and p.returncode:
        # Keep diagnostic outputs local; commands and input may contain passwords.
        (PRIVATE/'last-error.txt').write_bytes(p.stderr+p.stdout)
        raise RuntimeError(f'Command failed ({p.returncode}); see private/last-error.txt')
    return p

def dc(*args,data=None,account='runtime',check=True):
    e=os.environ.copy();e.update(envs)
    user,key={'baseline':('wp_owner','OWNER_PASSWORD'),'runtime':('wp_runtime','RUNTIME_PASSWORD'),
              'observed':('wp_observed','OBSERVED_PASSWORD'),'refined':('wp_refined','REFINED_PASSWORD')}[account]
    e['APP_DB_USER']=user;e['APP_DB_PASSWORD']=envs[key]
    return cmd(['docker','compose','--env-file',str(ENV),'-f',str(ROOT/'compose.yaml'),*args],data,e,check)

def sql(statement,user='root',check=True):
    key={'root':'ROOT_PASSWORD','wp_owner':'OWNER_PASSWORD','wp_runtime':'RUNTIME_PASSWORD',
         'wp_observed':'OBSERVED_PASSWORD','wp_refined':'REFINED_PASSWORD'}[user]
    shell='MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb -uroot --batch --raw --skip-column-names'
    if user!='root':
        return dc('exec','-T','-e','MYSQL_PWD='+envs[key],'db','mariadb','-u'+user,'--batch','--raw','--skip-column-names',data=statement.encode(),check=check)
    return dc('exec','-T','db','sh','-c',shell,data=statement.encode(),check=check)

def save(name,obj):
    (RESULTS/name).write_text(json.dumps(obj,indent=2)+'\n')

def php(code,account='runtime'):
    return dc('exec','-T','wordpress','php','-r',code,account=account).stdout.decode()

def switch(account):
    dc('up','-d','--no-deps','--force-recreate','wordpress',account=account)
    for _ in range(50):
        p=dc('exec','-T','wordpress','php','-r','require "/var/www/html/wp-load.php"; echo "READY:".$wpdb->get_var("SELECT CURRENT_USER()");',account=account,check=False)
        if b'READY:' in p.stdout:
            return p.stdout.decode()
        time.sleep(1)
    raise RuntimeError('WordPress did not become ready')

def restore():
    sql('DROP DATABASE wordpress; CREATE DATABASE wordpress CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;')
    sql('USE wordpress;\n'+(PRIVATE/'dataset.sql').read_text())

def ensure_baseline_core():
    current=dc('exec','-T','wordpress','php','-r','require "/var/www/html/wp-includes/version.php"; echo $wp_version;').stdout.decode().strip()
    if current!='6.8.3':
        backup=PRIVATE/'core-before-upgrade.tar.gz'
        if not backup.exists():raise RuntimeError('Baseline core missing; use a fresh research deployment')
        dc('exec','-T','wordpress','tar','-xzf','-','-C','/var/www/html',data=backup.read_bytes())

def reset_baseline():
    ensure_baseline_core();restore();switch('runtime')
    print('Restored research core and dataset to the 6.8.3 baseline',flush=True)

def setup():
    if (PRIVATE/'dataset.sql').exists():
        raise RuntimeError('Research dataset already exists; run the restore phase to reset it without overwriting the snapshot')
    dc('up','-d',account='baseline')
    for _ in range(60):
        p=dc('exec','-T','wordpress','test','-f','/var/www/html/wp-config.php',check=False)
        if p.returncode==0:break
        time.sleep(1)
    schema=(ROOT/'sql/001_roles.sql').read_text().replace('__RUNTIME_PASSWORD__',envs['RUNTIME_PASSWORD'])
    sql(schema)
    seed=dc('exec','-T','wordpress','php','/opt/t1b/seed.php',data=envs['ADMIN_PASSWORD'].encode(),account='baseline')
    save('dataset.json',json.loads(seed.stdout))
    dump=dc('exec','-T','db','sh','-c','MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb-dump -uroot --single-transaction --skip-comments wordpress').stdout
    (PRIVATE/'dataset.sql').write_bytes(dump)
    table_privs=[r.split('\t')[0].upper() for r in sql('SHOW PRIVILEGES;').stdout.decode().splitlines() if 'Tables' in r.split('\t')[1]]
    grants={}
    for account in ['wp_owner','wp_runtime']:
        grants[account]={'schema_privileges':sql(f"SELECT PRIVILEGE_TYPE FROM information_schema.SCHEMA_PRIVILEGES WHERE GRANTEE=CONCAT(CHAR(39),'{account}',CHAR(39),'@',CHAR(39),'%',CHAR(39)) AND TABLE_SCHEMA='wordpress' ORDER BY PRIVILEGE_TYPE;").stdout.decode().splitlines(),
                         'grantable':sql(f"SELECT DISTINCT IS_GRANTABLE FROM information_schema.SCHEMA_PRIVILEGES WHERE GRANTEE=CONCAT(CHAR(39),'{account}',CHAR(39),'@',CHAR(39),'%',CHAR(39));").stdout.decode().splitlines()}
    save('grants.json',{'accounts':grants,'table_scoped_privileges':table_privs})
    info={'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
          'host':{'system':platform.system(),'release':platform.release(),'machine':platform.machine(),'cpus':os.cpu_count()},
          'docker':cmd(['docker','version','--format','{{json .}}']).stdout.decode(),
          'db_version':sql('SELECT VERSION();').stdout.decode().strip(),
          'wordpress_version':json.loads(seed.stdout)['version'],
          'compose_sha256':hashlib.sha256((ROOT/'compose.yaml').read_bytes()).hexdigest(),
          'k6_image':K6_IMAGE,'python_version':platform.python_version(),'logging':'general log TABLE for functional traces only; disabled for load',
          'workload':'30 seeded posts; 23 functional checks; 4 read URLs, 4 VUs, 30 s, 5 repetitions/account'}
    save('environment.json',info)
    cmd(['docker','pull',K6_IMAGE])
    save('image-identities.json',json.loads(cmd(['docker','image','inspect',K6_IMAGE,
         'wordpress@sha256:30bff39330d1693b0ce13d32fc9b7bb67193064f040b7d60d3494e136fa599d4',
         'mariadb@sha256:5e73baf8179b29f115101bb102763a47a017361f3e9792daccba6646c3ab1532',
         '--format','{{json .}}']).stdout.decode().replace('}\n{','},\n{').join(['[',']'])))
    switch('runtime');print('Setup complete: isolated synthetic lab at localhost:8081',flush=True)

def capture(account,rep):
    sql("SET GLOBAL general_log=OFF; SET GLOBAL log_output='TABLE'; TRUNCATE TABLE mysql.general_log; SET GLOBAL general_log=ON;")
    result=functional(envs['ADMIN_PASSWORD'],RESULTS/f'functional-{account}-{rep}.json',screenshot=rep==1)
    sql('SET GLOBAL general_log=OFF;')
    user='wp_owner' if account=='baseline' else 'wp_runtime'
    rows=sql("SELECT JSON_OBJECT('time',event_time,'thread',thread_id,'command',command_type,'query',argument) FROM mysql.general_log WHERE user_host LIKE '"+user+"[%';").stdout.decode()
    (PRIVATE/f'queries-{account}-{rep}.jsonl').write_text(rows)
    if result['passed']!=result['total']:
        raise RuntimeError(f'{account} functional workload failed: {result["passed"]}/{result["total"]}')
    return result

def experiments():
    ensure_baseline_core()
    for rep in range(1,6):
        order=['baseline','runtime'] if rep%2 else ['runtime','baseline']
        for account in order:
            restore();identity=switch(account)
            capture(account,rep)
            restore()
            # Identical warm-up, no query tracing during timing.
            dc('exec','-T','wordpress','php','-r','for($i=0;$i<8;$i++){file_get_contents("http://localhost/?p=4");}')
            target=f'load-{account}-{rep}'
            k=cmd(['docker','run','--rm','--network','t1b-research_default','-v',str(ROOT/'workload')+':/work:ro',
                '-v',str(RESULTS)+':/results',K6_IMAGE,'run','--quiet',
                '--summary-export','/results/'+target+'.json','--out','json=/results/'+target+'.jsonl','/work/load.js'],check=False)
            (RESULTS/(target+'.txt')).write_bytes(k.stdout+k.stderr)
            if k.returncode:raise RuntimeError(f'k6 failed: {target}, see results output')
            print(f'Completed {account} repetition {rep}/5: functional 23/23 and k6',flush=True)
    restore();switch('runtime')

def ablations():
    out=[]
    for privilege in ['SELECT','INSERT','UPDATE','DELETE']:
        restore();switch('runtime')
        sql(f"REVOKE {privilege} ON wordpress.* FROM 'wp_runtime'@'%';")
        sql("SET GLOBAL general_log=OFF; SET GLOBAL log_output='TABLE'; TRUNCATE TABLE mysql.general_log; SET GLOBAL general_log=ON;")
        try:
            obj=functional(envs['ADMIN_PASSWORD'],RESULTS/f'ablation-{privilege.lower()}.json',False)
            # Explicit permission probe verifies the DBMS denial, independent of UI error handling.
            query={'SELECT':'SELECT * FROM wordpress.wp_posts LIMIT 1;',
                   'INSERT':"INSERT INTO wordpress.wp_options(option_name,option_value,autoload) VALUES ('t1b_probe','x','no');",
                   'UPDATE':"UPDATE wordpress.wp_options SET option_value='x' WHERE option_name='t1b_probe';",
                   'DELETE':"DELETE FROM wordpress.wp_options WHERE option_name='t1b_probe';"}[privilege]
            probe=sql(query,'wp_runtime',check=False)
            out.append({'removed':privilege,'functional_passed':obj['passed'],'defined':obj['total'],
                        'failed_checks':[r for r in obj['results'] if not r['pass']],
                        'probe_exit':probe.returncode,'dbms_error':probe.stderr.decode().strip()[-550:]})
        finally:
            sql('SET GLOBAL general_log=OFF;')
            user='wp_runtime'
            rows=sql("SELECT JSON_OBJECT('time',event_time,'thread',thread_id,'command',command_type,'query',argument) FROM mysql.general_log WHERE user_host LIKE 'wp_runtime[%';").stdout.decode()
            (PRIVATE/f'ablation-{privilege}.jsonl').write_text(rows)
            sql(f"GRANT {privilege} ON wordpress.* TO 'wp_runtime'@'%';")
        restore();switch('runtime')
        verified=functional(envs['ADMIN_PASSWORD'],RESULTS/f'ablation-{privilege.lower()}-restored.json',False)
        out[-1]['after_regrant_passed']=verified['passed']
        out[-1]['after_regrant_total']=verified['total']
        save('ablations.json',out)
        print(f'Privilege ablation complete: {privilege}',flush=True)
    restore();switch('runtime');save('ablations.json',out)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['setup','run','ablations','restore']);a=parser.parse_args()
    {'setup':setup,'run':experiments,'ablations':ablations,'restore':reset_baseline}[a.phase]()
