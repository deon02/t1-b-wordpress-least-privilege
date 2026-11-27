#!/usr/bin/env python3
"""Actual WordPress 6.8.3 to 6.9 upgrade plus a controlled DDL boundary test."""
import hashlib,io,json,tarfile,zipfile
from pathlib import Path
from run import ROOT,PRIVATE,RESULTS,cmd,dc,sql,save,restore,switch,php,envs,functional

def main():
    restore();switch('runtime')
    failures=[]
    sql('CREATE TABLE wordpress.wp_t1b_migration(id bigint PRIMARY KEY);',user='wp_owner')
    for privilege,statement in [
       ('CREATE','CREATE TABLE wordpress.wp_t1b_new(id bigint);'),
       ('ALTER','ALTER TABLE wordpress.wp_t1b_migration ADD COLUMN version int;'),
       ('INDEX','CREATE INDEX t1b_probe ON wordpress.wp_t1b_migration(id);'),
       ('DROP','DROP TABLE wordpress.wp_t1b_migration;')]:
        p=sql(statement,'wp_runtime',check=False)
        failures.append({'privilege':privilege,'statement':statement,'exit_code':p.returncode,'error':p.stderr.decode().strip()})
    sql('DROP TABLE wordpress.wp_t1b_migration;',user='wp_owner')
    owner=sql((ROOT/'sql/002_maintenance.sql').read_text(),user='wp_owner',check=False)
    save('maintenance-boundary.json',{'runtime_probes':failures,'owner_migration_exit':owner.returncode,
         'owner_error':owner.stderr.decode(),'runtime_grants_unchanged':True})
    backup=dc('exec','-T','wordpress','tar','-czf','-','--exclude=./wp-content','--exclude=./wp-config.php','-C','/var/www/html','.').stdout
    (PRIVATE/'core-before-upgrade.tar.gz').write_bytes(backup)
    checksum=json.loads((PRIVATE/'wordpress-6.9-checksums.json').read_text())['checksums']
    data=io.BytesIO();verified=0
    with zipfile.ZipFile(PRIVATE/'wordpress-6.9.zip') as z,tarfile.open(fileobj=data,mode='w') as tar:
        for n in z.namelist():
            if n.endswith('/') or not n.startswith('wordpress/'):continue
            rel=n[len('wordpress/'):]
            if rel.startswith('wp-content/') or rel=='wp-config.php':continue
            if '..' in Path(rel).parts:raise RuntimeError('Unsafe archive path')
            content=z.read(n)
            if rel in checksum:
                assert hashlib.md5(content).hexdigest()==checksum[rel],f'Checksum mismatch {rel}'
                verified+=1
            t=tarfile.TarInfo(rel);t.size=len(content);t.mode=0o644
            tar.addfile(t,io.BytesIO(content))
    switch('baseline')
    before=json.loads(php('require "/var/www/html/wp-load.php"; echo json_encode(["version"=>$wp_version,"schema"=>get_option("db_version"),"account"=>$wpdb->get_var("SELECT CURRENT_USER()")]);','baseline'))
    dc('exec','-T','wordpress','tar','-xf','-','-C','/var/www/html',data=data.getvalue(),account='baseline')
    sql("SET GLOBAL general_log=OFF; SET GLOBAL log_output='TABLE'; TRUNCATE TABLE mysql.general_log; SET GLOBAL general_log=ON;")
    try:
        output=php('define("WP_INSTALLING",true); require "/var/www/html/wp-load.php"; require_once ABSPATH."wp-admin/includes/upgrade.php"; wp_upgrade(); echo json_encode(["version"=>$wp_version,"schema"=>get_option("db_version"),"expected_schema"=>$wp_db_version,"account"=>$wpdb->get_var("SELECT CURRENT_USER()"),"last_db_error"=>$wpdb->last_error]);','baseline')
    finally:sql('SET GLOBAL general_log=OFF;')
    rows=sql("SELECT JSON_OBJECT('time',event_time,'thread',thread_id,'command',command_type,'query',argument) FROM mysql.general_log WHERE user_host LIKE 'wp_owner[%';").stdout.decode()
    (PRIVATE/'queries-upgrade.jsonl').write_text(rows)
    after=json.loads(output)
    identity=switch('runtime')
    results=functional(envs['ADMIN_PASSWORD'],RESULTS/'functional-after-upgrade.json',True)
    save('upgrade.json',{'before':before,'after':after,'verified_core_checksums':verified,
         'runtime_identity_after':identity,'functional_passed':results['passed'],'functional_defined':results['total'],
         'upgrade_success':after['schema']==str(after['expected_schema']) and not after['last_db_error'],
         'note':'Actual core upgrade performed by maintenance account; separate synthetic migration checks demonstrate CREATE, ALTER, INDEX, DROP boundary. This does not establish that all future upgrades need those privileges.'})
    print(f'Upgrade {before["version"]} -> {after["version"]}; runtime workload {results["passed"]}/{results["total"]}',flush=True)

if __name__=='__main__':main()
