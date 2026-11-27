"""Playwright login + authenticated REST workflow and public browser assertions."""
import base64, json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

FEATURES = ['login','dashboard','publish_post','public_view','edit_post','create_page',
            'create_category','create_tag','assign_taxonomy','upload_media','create_comment',
            'moderate_comment','create_user','edit_user','trash_post','restore_post','delete_post',
            'delete_page','delete_media','delete_comment','delete_user','delete_category','delete_tag']

def run(password, output, screenshot=True):
    results=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(base_url='http://localhost:8081')
        page=context.new_page()
        page.set_default_timeout(10000)
        def record(name, fn):
            start=time.perf_counter()
            try:
                result=fn();results.append({'feature':name,'pass':True,'seconds':time.perf_counter()-start});return result
            except Exception as e:
                results.append({'feature':name,'pass':False,'error':str(e)[:350]});raise
        def login():
            page.goto('/wp-login.php');page.locator('#user_login').fill('researcher')
            page.locator('#user_pass').fill(password);page.locator('#wp-submit').click()
            page.wait_for_url('**/wp-admin/**');assert page.locator('#wpadminbar').count()==1
        try:
            record('login',login)
            record('dashboard',lambda: page.locator('#wpbody-content').wait_for())
            nonce=page.evaluate('window.wpApiSettings ? window.wpApiSettings.nonce : null')
            if not nonce:
                page.goto('/wp-admin/post-new.php');nonce=page.evaluate('wpApiSettings.nonce')
            def api(method,path, data=None, binary=None, headers=None):
                h={'X-WP-Nonce':nonce};h.update(headers or {})
                kw={'method':method,'headers':h}
                if data is not None:kw['data']=data
                if binary is not None:kw['data']=binary
                r=context.request.fetch('/?rest_route=/wp/v2/'+path,**kw)
                assert r.ok, f'{method} {path}: HTTP {r.status}: {r.text()[:250]}'
                return r.json()
            post=record('publish_post',lambda:api('POST','posts',{'title':'Controlled functional post', 'content':'Original controlled body', 'status':'publish','comment_status':'open'}))
            def view():
                page.goto('/?p='+str(post['id']));assert 'Original controlled body' in page.locator('body').inner_text()
            record('public_view',view)
            def edit():
                api('POST','posts/'+str(post['id']),{'content':'Updated controlled body'})
                page.goto('/?p='+str(post['id']));assert 'Updated controlled body' in page.locator('body').inner_text()
            record('edit_post',edit)
            if screenshot:page.screenshot(path=str(Path(output).with_suffix('.png')),full_page=True)
            pg=record('create_page',lambda:api('POST','pages',{'title':'Controlled page','content':'Synthetic page','status':'publish'}))
            cat=record('create_category',lambda:api('POST','categories',{'name':'Research category'}))
            tag=record('create_tag',lambda:api('POST','tags',{'name':'Research tag'}))
            record('assign_taxonomy',lambda:api('POST','posts/'+str(post['id']),{'categories':[cat['id']],'tags':[tag['id']]}))
            png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aX1sAAAAASUVORK5CYII=')
            media=record('upload_media',lambda:api('POST','media',binary=png,headers={'Content-Type':'image/png','Content-Disposition':'attachment; filename="research.png"'}))
            comment=record('create_comment',lambda:api('POST','comments',{'post':post['id'],'content':'Synthetic research comment'}))
            record('moderate_comment',lambda:api('POST','comments/'+str(comment['id']),{'status':'hold'}))
            user=record('create_user',lambda:api('POST','users',{'username':'synthetic_reader','email':'reader@example.invalid','password':password,'roles':['subscriber']}))
            record('edit_user',lambda:api('POST','users/'+str(user['id']),{'description':'Synthetic test user'}))
            record('trash_post',lambda:api('DELETE','posts/'+str(post['id'])))
            record('restore_post',lambda:api('POST','posts/'+str(post['id']),{'status':'publish'}))
            record('delete_comment',lambda:api('DELETE','comments/'+str(comment['id'])+'&force=true'))
            record('delete_post',lambda:api('DELETE','posts/'+str(post['id'])+'&force=true'))
            record('delete_page',lambda:api('DELETE','pages/'+str(pg['id'])+'&force=true'))
            record('delete_media',lambda:api('DELETE','media/'+str(media['id'])+'&force=true'))
            record('delete_user',lambda:api('DELETE','users/'+str(user['id'])+'&force=true&reassign=1'))
            record('delete_category',lambda:api('DELETE','categories/'+str(cat['id'])+'&force=true'))
            record('delete_tag',lambda:api('DELETE','tags/'+str(tag['id'])+'&force=true'))
        except Exception:
            page.screenshot(path=str(Path(output).with_suffix('.failure.png')),full_page=True)
        finally:
            browser.close()
    obj={'features_defined':FEATURES,'results':results,'passed':sum(r['pass'] for r in results),'total':len(FEATURES),
         'method':'Playwright browser login and public views; cookie-authenticated REST mutations'}
    Path(output).write_text(json.dumps(obj,indent=2));return obj
