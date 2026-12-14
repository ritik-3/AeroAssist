"""Browser acceptance tests. Run with installed Playwright Chromium or system Chromium."""
import os,sys,time,socket,subprocess,tempfile,shutil
from pathlib import Path
import pytest,httpx
from playwright.sync_api import sync_playwright,expect

pytestmark=pytest.mark.browser
@pytest.fixture(scope='module')
def site():
    with tempfile.TemporaryDirectory(prefix='aero-browser-') as d:
        with socket.socket() as sock: sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
        url=f'http://127.0.0.1:{port}'
        env={**os.environ,'DATABASE_URL':'sqlite:///'+str(Path(d)/'browser.db'),'DEMO_MODE':'true','LLM_MODEL':'demo','EMBEDDING_MODEL':'hash','QDRANT_URL':'','RERANKER_MODEL':'','REDIS_URL':''}
        with open(Path(d)/'server.log','w+') as log:
            p=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],env=env,stdout=log,stderr=log)
            try:
                for _ in range(100):
                    if p.poll() is not None: break
                    try:
                        if httpx.get(url+'/api/health',timeout=1).status_code==200: break
                    except httpx.RequestError: pass
                    time.sleep(.1)
                else: pytest.fail('Browser test server did not start')
                if p.poll() is not None: log.seek(0);pytest.fail(log.read())
                yield url
            finally:
                p.terminate()
                try: p.wait(timeout=5)
                except subprocess.TimeoutExpired: p.kill();p.wait()
@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as p:
        executable=os.getenv('CHROMIUM_PATH') or shutil.which('chromium') or shutil.which('chromium-browser')
        try: b=p.chromium.launch(headless=True,executable_path=executable,args=['--no-sandbox'])
        except Exception as e: pytest.fail('Chromium unavailable; install with python -m playwright install chromium. '+str(e))
        yield b;b.close()
@pytest.fixture
def page(browser,site):
    context=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True)
    p=context.new_page();p.set_default_timeout(10000);errors=[];p.on('pageerror',lambda err:errors.append(str(err)))
    yield p
    context.close();assert not errors,errors

def login(page,site,role='traveler'):
    page.goto(site+'/login');page.get_by_role('button',name='Demo '+role,exact=True).click();expect(page.get_by_role('button',name='Sign out')).to_be_visible()

def test_desktop_home_flight_checkout_itinerary(page,site):
    page.goto(site);expect(page.get_by_role('heading',name='Good journeys start here.')).to_be_visible()
    page.get_by_role('button',name='Find flights').click();expect(page.get_by_text('2 flights found')).to_be_visible()
    page.get_by_role('link',name='Select flight').first.click();expect(page.get_by_role('heading',name='Sign in to continue')).to_be_visible()
    page.get_by_role('link',name='Sign in / Try demo').click();page.get_by_role('button',name='Demo traveler',exact=True).click();expect(page.get_by_role('heading',name='Review your trip')).to_be_visible()
    page.get_by_label('Passenger name').fill('Browser passenger');page.get_by_role('checkbox',name='I understand').check();page.get_by_role('button',name='Confirm demo booking').click()
    expect(page.get_by_role('heading',name='My bookings')).to_be_visible();expect(page.get_by_text('Browser passenger',exact=False)).to_be_visible()
    with page.expect_download() as info: page.get_by_role('button',name='Itinerary').first.click()
    assert info.value.suggested_filename.startswith('itinerary-')
    assert 'Not valid for travel' in Path(info.value.path()).read_text()
    page.get_by_role('button',name='Cancel / refund').first.click();expect(page.get_by_role('heading',name='Confirm cancellation')).to_be_visible()
    page.get_by_role('checkbox',name='I explicitly confirm').check();page.get_by_role('button',name='Confirm cancellation',exact=True).click();expect(page.get_by_text('Cancelled',exact=True).first).to_be_visible()

def test_chat_citations_history_and_ticket(page,site):
    login(page,site);page.get_by_role('link',name='AI support',exact=True).click();expect(page.get_by_role('heading',name='Hi Demo, where can I help?')).to_be_visible()
    page.get_by_role('button',name='Baggage What is the Economy baggage allowance?').click();expect(page.get_by_text('Source [1] · Baggage Policy',exact=False)).to_be_visible()
    expect(page.locator('.answer').last).to_contain_text('15 kg');page.get_by_text('Source [1] · Baggage Policy',exact=False).click();expect(page.locator('details.source[open]')).to_be_visible()
    expect(page.get_by_role('button',name='Send ↑')).to_be_enabled();page.get_by_role('button',name='New chat',exact=False).click();expect(page.get_by_role('heading',name='Hi Demo, where can I help?')).to_be_visible();page.get_by_role('button',name='What is the Economy baggage allowance?',exact=True).click();expect(page.locator('.answer').last).to_contain_text('15 kg')
    expect(page.get_by_role('button',name='Send ↑')).to_be_enabled();page.get_by_label('Message AeroAssist').fill('Connect me to a human agent');page.get_by_role('button',name='Send ↑').click();page.get_by_role('button',name='Review support ticket').click();expect(page.get_by_role('heading',name='Create support ticket')).to_be_visible();page.get_by_role('button',name='Submit support ticket').click();expect(page.get_by_role('heading',name='Support tickets')).to_be_visible();expect(page.get_by_text('Customer support request',exact=False)).to_be_visible()

def test_admin_knowledge_models_and_rbac(page,site):
    login(page,site,'admin');expect(page.get_by_role('heading',name='Operations center')).to_be_visible();page.get_by_role('link',name='Knowledge base',exact=True).click();expect(page.get_by_role('heading',name='Upload policy document')).to_be_visible()
    page.get_by_label('Policy title').fill('Browser lounge policy');page.get_by_label('Policy content').fill('Orchidlounge test access costs 500 credits.');page.get_by_role('button',name='Save policy').click();expect(page.get_by_role('cell',name='Browser lounge policy')).to_be_visible()
    page.get_by_label('Search policies').fill('Orchidlounge test access');page.get_by_role('button',name='Retrieve',exact=True).click();expect(page.get_by_text('#1 Browser lounge policy',exact=False)).to_be_visible()
    page.get_by_role('link',name='AI models',exact=True).click();expect(page.get_by_role('heading',name='LLM routing')).to_be_visible();page.get_by_label('Provider',exact=True).select_option('openai');page.get_by_label('Exact model / deployment ID').fill('test-model');page.get_by_label('Fallback model (optional)').fill('demo')
    with page.expect_response(lambda r: r.url.endswith('/api/admin/models') and r.request.method=='GET'):
        page.get_by_role('button',name='Save configuration').click()
    expect(page.get_by_label('Exact model / deployment ID')).to_have_value('test-model')
    page.get_by_label('Provider',exact=True).select_option('demo');page.get_by_label('Fallback model (optional)').fill('')
    with page.expect_response(lambda r: r.url.endswith('/api/admin/models') and r.request.method=='GET'):
        page.get_by_role('button',name='Save configuration').click()
    expect(page.get_by_label('Provider',exact=True)).to_have_value('demo')
    page.get_by_role('button',name='Sign out').click();login(page,site);page.goto(site+'/admin');expect(page.get_by_role('heading',name='Administrator access required')).to_be_visible()

def test_mobile_layout_and_theme(browser,site):
    context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,device_scale_factor=1,has_touch=True);page=context.new_page();page.goto(site);expect(page.get_by_role('button',name='Find flights')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+1')
    page.get_by_role('button',name='Toggle color theme').click();expect(page.locator('html')).to_have_attribute('data-theme','dark')
    page.get_by_role('link',name='Ask AeroAssist').click();expect(page.get_by_role('heading',name='Sign in to continue')).to_be_visible();page.get_by_role('link',name='Sign in / Try demo').click();page.get_by_role('button',name='Demo traveler',exact=True).click();expect(page.get_by_role('heading',name='Hi Demo, where can I help?')).to_be_visible();assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+1')
    page.get_by_role('button',name='Baggage What is the Economy baggage allowance?').click();expect(page.locator('.answer').last).to_contain_text('15 kg');context.close()
