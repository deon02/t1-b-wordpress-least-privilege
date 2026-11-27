#!/usr/bin/env python3
"""Visible WordPress demonstration using real browser actions and database checks."""
import argparse,datetime,json,time,uuid,re,fcntl
from pathlib import Path
from playwright.sync_api import sync_playwright, Error as PlaywrightError
from run import ROOT,PRIVATE,RESULTS,envs,switch,php,sql

PANEL=r'''(() => {
 if(window.top!==window)return;
 window.t1bRender=(state)=>{
  if(!document.body)return;
  let p=document.getElementById('t1b-playwright-panel');
  if(!p){p=document.createElement('aside');p.id='t1b-playwright-panel';p.setAttribute('aria-live','polite');document.body.appendChild(p);}
  const color=state.tone==='failure'?'#a32020':state.tone==='success'?'#176a3b':'#185f66';
  p.style.cssText=`position:fixed;right:16px;bottom:16px;z-index:2147483647;width:520px;max-width:calc(100vw - 32px);max-height:calc(100dvh - 32px);overflow-y:auto;background:#fff;color:#17212b;border:4px solid ${color};padding:18px;font:16px/1.4 Arial,sans-serif;text-align:left;box-sizing:border-box`;
  p.replaceChildren();
  for(const [text,size,bold] of [['Playwright live demonstration',12,true],[state.title,24,true],[state.account,14,false],[state.detail,16,false]]){
   const e=document.createElement('div');e.textContent=text;e.style.cssText=`font-size:${size}px;font-weight:${bold?'700':'400'};margin-bottom:9px;white-space:pre-wrap;overflow-wrap:anywhere`;p.appendChild(e);
  }
  if(state.error){const d=document.createElement('details'),label=document.createElement('summary'),e=document.createElement('pre');label.textContent='Database confirmation';e.textContent=state.error;e.style.cssText='font:13px/1.4 monospace;white-space:pre-wrap';d.append(label,e);p.appendChild(d);}
  if(state.manual){const b=document.createElement('button');b.textContent=state.nextLabel||(state.final?'Finish demo':'Next step');b.style.cssText=`background:${color};color:white;border:0;padding:12px 22px;font:18px Arial;cursor:pointer;margin:4px 0 14px`;b.onclick=()=>localStorage.setItem('t1b-demo-next',state.token);p.insertBefore(b,p.children[2]||null);}
 };
 document.addEventListener('DOMContentLoaded',()=>{try{const s=JSON.parse(localStorage.getItem('t1b-demo-state'));if(s)window.t1bRender(s);}catch(e){}});
})();'''

def db_state(term):
    return json.loads(php('require "/var/www/html/wp-load.php";echo json_encode(["account"=>$wpdb->get_var("SELECT CURRENT_USER()"),"version"=>$wp_version,"category"=>get_term('+str(term)+',"category")->name]);'))

def reset_category(term):
    switch('baseline')
    php('require "/var/www/html/wp-load.php";$r=wp_update_term('+str(term)+',"category",["name"=>"Challenge category"]);if(is_wp_error($r))exit(1);','baseline')

def simple_demo(args):
    """One action, a red failure, then the same action succeeding after account switch."""
    fixture=json.loads((PRIVATE/'challenge-fixtures.json').read_text());term=int(fixture['term'])
    evidence=RESULTS/'playwright-simple';evidence.mkdir(exist_ok=True)
    outcomes=[];page=None;browser=None
    try:
        reset_category(term);switch('observed')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=args.headless,slow_mo=0 if args.headless else 250,args=['--window-size=1280,800'])
            context=browser.new_context(base_url='http://localhost:8081',viewport={'width':1280,'height':720} if args.headless else None)
            context.add_init_script(PANEL);page=context.new_page();page.set_default_timeout(20000)
            page.goto('/wp-login.php');page.locator('#user_login').fill('researcher');page.locator('#user_pass').fill(envs['ADMIN_PASSWORD'])
            page.locator('#wp-submit').click();page.wait_for_url('**/wp-admin/**',wait_until='domcontentloaded',timeout=30000)
            for label in ['observed','refined']:
                if label=='refined':switch('refined')
                before=db_state(term);assert before['account']==('wp_observed@%' if label=='observed' else 'wp_refined@%')
                page.goto('/wp-admin/term.php?taxonomy=category&tag_ID='+str(term)+'&post_type=post')
                page.locator('#name').fill('Renamed in the live demo')
                if not args.headless:page.wait_for_timeout(1200)
                page.get_by_role('button',name=re.compile(r'^Update(?: Category)?$')).click();page.wait_for_load_state('domcontentloaded')
                after=db_state(term)
                succeeded=after['category']=='Renamed in the live demo'
                assert succeeded==(label=='refined')
                error=''
                if label=='observed':
                    probe=sql("UPDATE wordpress.wp_terms SET name='Renamed in the live demo' WHERE term_id="+str(term)+';','wp_observed',False)
                    assert probe.returncode and 'ERROR 1142' in probe.stderr.decode()
                    error=probe.stderr.decode().strip().splitlines()[-1]
                page.goto('/wp-admin/edit-tags.php?taxonomy=category')
                row=page.locator('#tag-'+str(term));assert row.locator('.row-title').inner_text()==after['category']
                row.evaluate('(e,c)=>{e.style.outline="4px solid "+c;e.style.outlineOffset="-4px"}', '#176a3b' if succeeded else '#a32020')
                token=uuid.uuid4().hex
                state={'title':'SUCCEEDED — the category was renamed' if succeeded else 'FAILED — the category was NOT renamed',
                    'account':'Same WordPress administrator: researcher\nDatabase account: '+after['account'],
                    'detail':('Requested name: Renamed in the live demo\nSaved name: '+after['category']+'\n\n'+
                        ('The same action now works because this database account has the missing UPDATE permission.' if succeeded else
                         'The database refused the change because wp_observed lacks UPDATE on wp_terms.\n\nThis is the failure. Click below to try the repaired account.')),
                    'tone':'success' if succeeded else 'failure','error':error,'manual':args.manual,'token':token,
                    'nextLabel':'Close demo' if succeeded else 'Try the repaired account','final':succeeded}
                page.evaluate('(s)=>{localStorage.setItem("t1b-demo-state",JSON.stringify(s));window.t1bRender(s)}',state)
                if args.manual:
                    bounds=page.get_by_role('button',name=state['nextLabel'],exact=True).bounding_box()
                    height=page.evaluate('window.innerHeight')
                    assert bounds and bounds['y']>=0 and bounds['y']+bounds['height']<=height,'Demo button must fit inside the visible browser viewport'
                item={'account':after['account'],'requested_name':'Renamed in the live demo','stored_name':after['category'],
                      'operation_succeeded':succeeded,'expected_outcome_verified':True,'db_error':error}
                outcomes.append(item)
                (evidence/'results.json').write_text(json.dumps({'method':'Actual category edit form; persisted-value checks; separate benign denial confirmation','outcomes':outcomes},indent=2)+'\n')
                page.screenshot(path=str(evidence/('02-rename-succeeded.png' if succeeded else '01-rename-failed.png')),full_page=False)
                print(('SUCCEEDED' if succeeded else 'FAILED as expected')+': category rename under '+after['account'],flush=True)
                if args.manual:
                    print('Waiting for your click: '+state['nextLabel'],flush=True)
                    page.wait_for_function('(t)=>localStorage.getItem("t1b-demo-next")===t',arg=token,timeout=0)
                elif not args.headless:page.wait_for_timeout(max(args.step_delay,6)*1000)
            print('Verified: one real failed action and the same action succeeding after repair.',flush=True)
            if not args.headless and args.hold_seconds>0:
                deadline=time.monotonic()+args.hold_seconds
                while time.monotonic()<deadline and not page.is_closed():page.wait_for_timeout(500)
            browser.close();browser=None
    except PlaywrightError:
        if page is not None and page.is_closed():print('Demo window closed.',flush=True)
        else:raise
    finally:
        if browser:
            try:browser.close()
            except Exception:pass
        switch('refined')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--headless',action='store_true')
    parser.add_argument('--manual',action='store_true',help='Pause at each explanation until Next step is clicked')
    parser.add_argument('--full',action='store_true',help='Include publishing and the structural-command check; default shows only the clear failure-and-repair comparison')
    parser.add_argument('--step-delay',type=float,default=3)
    parser.add_argument('--hold-seconds',type=int,default=120)
    args=parser.parse_args()
    if args.headless and args.manual:parser.error('Use automated mode for the headless check')
    if not (PRIVATE/'challenge-fixtures.json').exists():raise RuntimeError('Run the research setup and extend.py study before this demo')
    if not args.full:return simple_demo(args)
    fixture=json.loads((PRIVATE/'challenge-fixtures.json').read_text());term=int(fixture['term'])
    evidence=RESULTS/'playwright-live';evidence.mkdir(exist_ok=True)
    report={'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'method':'Real WordPress login and category edit form; authenticated REST publishing; read-back database checks; clearly labelled Playwright status panel',
            'checks':[]}
    browser=None;page=None
    try:
        reset_category(term);switch('observed')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=args.headless,slow_mo=0 if args.headless else 180,args=['--window-size=1280,800'])
            context=browser.new_context(base_url='http://localhost:8081',viewport={'width':1280,'height':720} if args.headless else None)
            context.add_init_script(PANEL);page=context.new_page();page.set_default_timeout(15000)
            def show(title,detail,account,filename=None,final=False):
                token=uuid.uuid4().hex
                state={'title':title,'detail':detail,'account':'Database identity: '+account,
                       'manual':args.manual,'token':token,'final':final}
                page.evaluate('(s)=>{localStorage.setItem("t1b-demo-state",JSON.stringify(s));window.t1bRender(s)}',state)
                if filename:page.screenshot(path=str(evidence/filename),full_page=False)
                if args.manual:
                    page.wait_for_function('(token)=>localStorage.getItem("t1b-demo-next")===token',arg=token,timeout=0)
                elif not args.headless:page.wait_for_timeout(args.step_delay*1000)
            page.goto('/wp-login.php');page.locator('#user_login').fill('researcher');page.locator('#user_pass').fill(envs['ADMIN_PASSWORD'])
            page.locator('#wp-submit').click();page.wait_for_url('**/wp-admin/**',wait_until='domcontentloaded',timeout=30000)
            state=db_state(term);assert state['account']=='wp_observed@%'
            show('1 · Normal WordPress access works','This account has 37 table privilege units learned from the original workload. Next, publish a post through the authenticated WordPress REST API.',state['account'])
            page.goto('/wp-admin/post-new.php')
            nonce=page.evaluate('wpApiSettings.nonce')
            def api(method,route,data=None):
                r=context.request.fetch('/?rest_route=/wp/v2/'+route,method=method,data=data,headers={'X-WP-Nonce':nonce})
                assert r.ok,f'WordPress REST operation failed: HTTP {r.status}'
                return r.json()
            found=api('GET','posts&search=Playwright%20Live%20Demo&per_page=100')
            post=next((x for x in found if x['title']['rendered']=='Playwright Live Demo'),None)
            body='This post was published live by the Playwright demonstration.'
            if post:post=api('POST','posts/'+str(post['id']),{'content':body,'status':'publish'})
            else:post=api('POST','posts',{'title':'Playwright Live Demo','content':body,'status':'publish'})
            page.goto('/?p='+str(post['id']));assert body in page.locator('body').inner_text()
            report['checks'].append({'check':'public_post_under_observed_policy','pass':True,'post_id':post['id']})
            show('2 · Publishing passed','The browser has opened the actual public post and verified its text. Now test an extra feature: category renaming.',state['account'],'01-publish-passed.png')
            def edit_category():
                page.goto('/wp-admin/term.php?taxonomy=category&tag_ID='+str(term)+'&post_type=post')
                page.locator('#name').fill('Playwright renamed category')
            def submit_category():
                button=page.get_by_role('button',name=re.compile(r'^Update(?: Category)?$'))
                if button.count()!=1:
                    controls=page.locator('input[type="submit"],button[type="submit"]').evaluate_all('(els)=>els.map(e=>({id:e.id,name:e.name,label:e.value||e.textContent}))')
                    raise RuntimeError('Category update control was not unique: '+json.dumps(controls))
                button.click();page.wait_for_load_state('domcontentloaded')
            edit_category()
            show('3 · Try an extra WordPress feature','The category edit form is filled in. The next step submits this real WordPress form using the 37-unit policy.',state['account'])
            submit_category()
            failed=db_state(term);assert failed['category']=='Challenge category','The observed policy unexpectedly permitted category rename'
            denied=sql("UPDATE wordpress.wp_terms SET name='Playwright renamed category' WHERE term_id="+str(term)+';','wp_observed',False)
            assert denied.returncode and 'ERROR 1142' in denied.stderr.decode()
            page.goto('/wp-admin/edit-tags.php?taxonomy=category');assert page.locator('#tag-'+str(term)+' .row-title').inner_text()=='Challenge category'
            report['checks'].append({'check':'category_rename_denied_under_observed_policy','pass':True,'stored_name':failed['category'],'database_error':denied.stderr.decode().strip().splitlines()[-1]})
            show('4 · The category did not change','The stored name is still “Challenge category”. A separate benign database probe confirms UPDATE is denied on wp_terms. A successful-looking screen is not enough: we check the stored value.',failed['account'],'02-rename-denied.png')
            show('5 · Switch to the repaired policy','The next step reconnects WordPress to the existing 45-unit repaired account. No new grants are made during this demonstration.',failed['account'])
            switch('refined');state=db_state(term);assert state['account']=='wp_refined@%'
            edit_category()
            show('6 · Repeat the same form','Same category and same requested name, now using wp_refined. The eight permissions identified by the challenge are already present in this account.',state['account'])
            submit_category()
            passed=db_state(term);assert passed['category']=='Playwright renamed category'
            page.goto('/wp-admin/edit-tags.php?taxonomy=category');assert page.locator('#tag-'+str(term)+' .row-title').inner_text()=='Playwright renamed category'
            report['checks'].append({'check':'category_rename_succeeds_under_refined_policy','pass':True,'stored_name':passed['category']})
            show('7 · The repair worked','The category now reads “Playwright renamed category” in WordPress and in the database. Next, verify that structural authority is still absent.',passed['account'],'03-rename-repaired.png')
            table='wp_t1b_demo_'+uuid.uuid4().hex[:10]
            probe=sql('CREATE TABLE wordpress.'+table+'(id bigint);','wp_refined',False)
            if probe.returncode==0:
                sql('DROP TABLE wordpress.'+table+';','wp_owner');raise RuntimeError('Unexpected CREATE authority in repaired account')
            assert 'ERROR 1142' in probe.stderr.decode()
            report['checks'].append({'check':'refined_account_still_denies_create','pass':True,'database_error':probe.stderr.decode().strip().splitlines()[-1]})
            report['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
            (evidence/'results.json').write_text(json.dumps(report,indent=2)+'\n')
            print('PASS: public post, observed-policy failure, repaired-policy success, and retained CREATE denial',flush=True)
            show('8 · Live demonstration passed','Publish: passed. Category rename: denied under the observed policy, passed after repair. CREATE TABLE: still denied. These checks ran against the live synthetic WordPress lab.',passed['account'],'04-final-result.png',True)
            if not args.headless:
                if args.hold_seconds>0:
                    end=time.monotonic()+args.hold_seconds
                    while time.monotonic()<end and not page.is_closed():page.wait_for_timeout(500)
            browser.close();browser=None
    except PlaywrightError:
        if page is not None and page.is_closed():
            print('Demonstration window closed; the repaired runtime account will be restored.',flush=True)
        else:
            if page is not None:
                page.screenshot(path=str(evidence/'last-failure.png'),full_page=False)
                errors=page.locator('#login_error,.notice-error,.wp-die-message').all_inner_texts()
                controls=page.locator('input[type="submit"],button[type="submit"]').evaluate_all('(els)=>els.map(e=>({id:e.id,label:e.value||e.textContent}))')
                print(json.dumps({'url':page.url,'visible_errors':errors,'submit_controls':controls}),flush=True)
            raise
    finally:
        # No credential changes or grant changes; restore the normal research account.
        if browser:
            try:browser.close()
            except Exception:pass
        switch('refined')

if __name__=='__main__':
    with (PRIVATE/'playwright-demo.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('Another live demo is running; close that browser before starting a new run.')
        main()
