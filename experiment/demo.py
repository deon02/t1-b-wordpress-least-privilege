"""Show current research identity and recorded results; --live repeats the feature demo."""
import json,sys
from run import RESULTS,envs,php,sql,functional
identity=json.loads(php('require "/var/www/html/wp-load.php"; echo json_encode(["wordpress"=>$wp_version,"database_account"=>$wpdb->get_var("SELECT CURRENT_USER()"),"schema"=>get_option("db_version")]);'))
print(json.dumps(identity,indent=2))
for account in ['baseline','runtime']:
    runs=[json.loads((RESULTS/f'functional-{account}-{i}.json').read_text()) for i in range(1,6)]
    print(f'{account}: {sum(x["passed"] for x in runs)}/{sum(x["total"] for x in runs)} recorded checks')
print('PGR baseline 77.3%; runtime 22.9%; see results/privilege-analysis.json')
probe=sql('CREATE TABLE wordpress.wp_t1b_demo(id bigint);','wp_runtime',check=False)
if probe.returncode==0:
    sql('DROP TABLE wordpress.wp_t1b_demo;','wp_owner')
    raise RuntimeError('Unexpected runtime CREATE authority')
print('CREATE denied for runtime:',probe.stderr.decode().strip().splitlines()[-1])
if '--live' in sys.argv:
    r=functional(envs['ADMIN_PASSWORD'],RESULTS/'demo-live.json',True)
    print(f'Live feature demonstration: {r["passed"]}/{r["total"]}')
