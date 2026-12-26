import os,sys,subprocess,tempfile,secrets,time,urllib.request
from pathlib import Path
sys.path.insert(0,'.testdeps')
from playwright.sync_api import sync_playwright
base='http://127.0.0.1:13001'
key=secrets.token_hex(20)
with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
    env=dict(os.environ,VESTIS_ENV="test",VESTIS_DATABASE_URL="",VESTIS_QUEUE="local",DRAPE_DB=tmp+'/test.sqlite3',DRAPE_PORT='18065',DRAPE_ADMIN_KEY=key,DRAPE_API='http://127.0.0.1:18065')
    backend=subprocess.Popen([sys.executable,'app.py'],env=env,stdout=subprocess.DEVNULL)
    frontend=subprocess.Popen(['node','node_modules/next/dist/bin/next','start','-H','127.0.0.1','-p','13001'],env=env,cwd='frontend')
    try:
        for i in range(40):
            try:
                urllib.request.urlopen(base)
                break
            except OSError:time.sleep(.2)
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.set_default_timeout(6500)
        page.on('pageerror',lambda e:print('JS ERROR',e))
        page.on('response',lambda r:print(r.status,r.url) if r.status>=400 else None)
        def click(name):page.get_by_role('button',name=name,exact=True).click()
        def fit():assert page.evaluate('document.body.scrollWidth<=innerWidth'),page.url
        page.goto(base+'/studio/demo')
        page.wait_for_selector('#tryon-viewport')
        assert not page.locator('iframe').count()
        page.goto(base+'/manual/demo')
        page.wait_for_selector('.card')
        page.screenshot(path=tmp+'/studio.png')
        sys.path.insert(0,'.deps')
        from PIL import Image
        Image.open(tmp+'/studio.png').resize((720,500)).save('preview-test.png')
        click('Save Meher')
        click('Saved (1)')
        assert page.locator('.card').count()==1
        page.set_viewport_size(dict(width=375,height=812))
        fit()
        click('Upload photo')
        page.locator('input[type=file]').set_input_files(tmp+'/studio.png')
        page.wait_for_selector('.stage img')
        click('Original')
        click('Remove photo')
        page.goto(base+'/register')
        page.wait_for_load_state('networkidle')
        for name,value in dict(name='Silk Studio',slug='silk',email='test@example.org',password=key).items():
            page.fill('[name='+name+']',value)
        click('Create account')
        page.wait_for_selector('aside')
        fit()
        click('Integrations')
        page.locator('input[type=file]').set_input_files('frontend/public/sample.csv')
        click('Import products')
        page.wait_for_selector('text=Rose Kurta')
        fit()
        click('Edit Rose Kurta')
        page.fill('[name=name]','Rose Gold')
        click('Save product')
        page.wait_for_selector('text=Rose Gold')
        click('Billing')
        click('Add 100 test credits')
        page.wait_for_selector('text=100 test credits')
        click('Sign out')
        page.wait_for_url('**/login')
        page.goto(base+'/admin')
        page.wait_for_load_state('networkidle')
        page.fill('[name=key]',key)
        click('View stores')
        click('Suspend')
        page.wait_for_selector('text=Activate')
        page.goto(base+'/widget-demo')
        click('Preview in VESTIS')
        page.frame_locator('iframe').locator('h1').first.wait_for()
        print('PASS Next.js desktop + mobile, studio, favorites, registration, catalog, billing, logout, admin and widget')
        browser.close()
    finally:
        for process in [frontend,backend]:
            process.terminate()
            process.wait()

