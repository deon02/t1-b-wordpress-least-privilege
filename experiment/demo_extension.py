"""Show the policy generalisation result; --live repeats the two challenge outcomes."""
import json,sys
from run import RESULTS,PRIVATE,dc,switch,php
from extend import USERS
x=json.loads((RESULTS/'extension-analysis.json').read_text())
print('Recorded result: 37-unit policy passed the original 23 checks but only 5/13 additional checks.')
print('Recorded repair: 8 added table privileges; repaired policy passed 108/108 checks across 3 expanded repetitions.')
print('Recorded capability limit: content and account data remained writable under both restricted policies.')
if '--live' in sys.argv:
    fixture=json.loads((PRIVATE/'challenge-fixtures.json').read_text())
    for label in ['observed','refined']:
        switch('baseline')
        code='require "/var/www/html/wp-load.php"; $f=json_decode('+json.dumps(json.dumps(fixture))+',true);'
        code+='foreach(["post","term","comment"] as $kind){update_metadata($kind,$f[$kind],"t1b_existing","original");delete_metadata($kind,$f[$kind],"t1b_new");}wp_update_term($f["term"],"category",["name"=>"Challenge category"]);'
        php(code,'baseline');switch(label)
        payload={'mode':'run','fixture':fixture}
        r=json.loads(dc('exec','-T','wordpress','php','/opt/t1b/challenge.php',data=json.dumps(payload).encode(),account=label).stdout)
        print(f'LIVE {r["identity"]}: {r["passed"]}/{r["total"]} checks passed')
        for item in r['results']:
            if not item['pass']:print('  '+item['feature']+': '+item['db_error'])
        assert r['passed']==(5 if label=='observed' else 13)
    print('Live demonstration complete; WordPress uses the repaired runtime account.')
