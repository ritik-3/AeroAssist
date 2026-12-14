import json,uuid,io
from datetime import date,timedelta
import pytest
from app.db import Session,Flight,Action,now
from app import providers
from app.auth import issue
from sqlalchemy import select
DAY=(date.today()+timedelta(days=3)).isoformat()

def events(r):
    assert r.status_code==200,r.text
    assert r.headers['content-type'].startswith('text/event-stream')
    return [(b.splitlines()[0][7:],json.loads(b.splitlines()[1][6:])) for b in r.text.strip().split('\n\n') if b.startswith('event: ')]
def chat(client,h,message,cid=None):
    e=events(client.post('/api/chat',headers=h,json={'message':message,'conversation_id':cid})); assert e[0][0]=='start'; assert e[-1][0]=='done'
    return ''.join(d['text'] for t,d in e if t=='delta'),next((d for t,d in e if t=='details'),{}),e

def create_booking(client,h):
    fs=client.get('/api/flights',params={'origin':'DEL','destination':'BOM','day':DAY}).json()
    r=client.post('/api/bookings',headers=h,json={'flight_id':fs[0]['id'],'passenger':'Test passenger','confirm':True})
    assert r.status_code==201,r.text
    return r.json()

def test_health_and_static(client):
    assert client.get('/api/health').json()['status']=='ok'
    for path in ['/','/flights','/checkout','/my-bookings','/support','/admin/models','/assets/app.js','/assets/styles.css']:
        r=client.get(path);assert r.status_code==200,path
    assert 'nosniff'==client.get('/').headers['x-content-type-options']
def test_login_does_not_leak_password(client,traveler):
    assert set(client.get('/api/auth/me',headers=traveler).json())=={'id','name','email','role'}
    assert client.post('/api/auth/login',json={'email':'traveler@aero.test','password':'wrong'}).status_code==401
    assert client.get('/api/bookings').status_code==401
    assert client.get('/api/bookings',headers={'Authorization':'Bearer invalid'}).status_code==401
def test_registration_role_injection(client):
    data={'email':uuid.uuid4().hex+'@test.example','name':'Tester','password':'TestPass123!','role':'admin'}
    assert client.post('/api/auth/register',json=data).status_code==422
    del data['role'];r=client.post('/api/auth/register',json=data);assert r.status_code==201 and r.json()['user']['role']=='customer'
    assert client.post('/api/auth/register',json=data).status_code==409
@pytest.mark.parametrize('path',['/api/admin/overview','/api/admin/documents','/api/admin/models','/api/admin/conversations','/api/admin/tickets','/api/admin/retrieve?query=baggage'])
def test_rbac(client,traveler,path): assert client.get(path,headers=traveler).status_code==403

def test_seed_and_flight_search(client,traveler):
    b=client.get('/api/bookings/AX7B92',headers=traveler).json();assert b['flight']['origin']=='DEL'
    f=client.get('/api/flights',params={'origin':'DEL','destination':'BOM','day':DAY}).json();assert len(f)==2
    assert f[0]['price']==6499
    assert client.get('/api/flight-status',params={'number':f[0]['number'],'day':DAY}).json()['status']=='On time'
    assert client.get('/api/flights',params={'origin':'XYZ'}).status_code==400
    assert client.get('/api/flights',params={'day':'not-a-date'}).status_code==422

def test_booking_isolation_and_itinerary(client,new_user,traveler):
    assert client.get('/api/bookings/AX7B92',headers=new_user).status_code==404
    assert client.get('/api/bookings/AX7B92/itinerary',headers=new_user).status_code==404
    b=create_booking(client,new_user);assert client.get('/api/bookings/'+b['pnr'],headers=traveler).status_code==404
    assert 'Not valid for travel' in client.get('/api/bookings/'+b['pnr']+'/itinerary',headers=new_user).text

def test_booking_requires_confirmation_and_inventory(client,new_user):
    f=client.get('/api/flights',params={'origin':'DEL','destination':'BOM','day':DAY}).json()[0]
    assert client.post('/api/bookings',headers=new_user,json={'flight_id':f['id'],'passenger':'Test','confirm':False}).status_code==400
    r=client.post('/api/bookings',headers=new_user,json={'flight_id':f['id'],'passenger':'Test','confirm':True});assert r.status_code==201
    assert client.get('/api/flights/'+str(f['id'])).json()['seats']==f['seats']-1

def test_cancel_confirm_idempotency_and_refund(client,new_user,traveler):
    b=create_booking(client,new_user);pnr=b['pnr'];f=b['flight'];path='/api/bookings/'+pnr
    q=client.post(path+'/quote',headers=new_user,json={'kind':'cancel'}).json();assert q['refund']==b['fare']-1500
    assert client.get(path,headers=new_user).json()['state']=='confirmed'
    a='/api/actions/'+q['action_id']+'/confirm'
    assert client.post(a,headers=traveler,json={'confirm':True}).status_code==404
    assert client.post(a,headers=new_user,json={'confirm':False}).status_code==400
    r=client.post(a,headers=new_user,json={'confirm':True});assert r.status_code==200 and r.json()['state']=='cancelled' and r.json()['refund']==q['refund']
    assert client.post(a,headers=new_user,json={'confirm':True}).status_code==409
    assert client.get('/api/flights/'+str(f['id'])).json()['seats']==f['seats']+1

def test_expired_and_stale_quote(client,new_user):
    b=create_booking(client,new_user);url='/api/bookings/'+b['pnr']+'/quote';q=client.post(url,headers=new_user,json={'kind':'cancel'}).json()
    with Session() as db:
        a=db.get(Action,q['action_id']);a.expires=now()-timedelta(minutes=1);db.commit()
    assert client.post('/api/actions/'+q['action_id']+'/confirm',headers=new_user,json={'confirm':True}).status_code==409
    one=client.post(url,headers=new_user,json={'kind':'cancel'}).json();two=client.post(url,headers=new_user,json={'kind':'cancel'}).json()
    assert client.post('/api/actions/'+one['action_id']+'/confirm',headers=new_user,json={'confirm':True}).status_code==200
    assert client.post('/api/actions/'+two['action_id']+'/confirm',headers=new_user,json={'confirm':True}).status_code==409

def test_reschedule_same_route_and_fee(client,new_user):
    b=create_booking(client,new_user);f=b['flight'];other=client.get('/api/flights',params={'origin':'DEL','destination':'BLR','day':DAY}).json()[0];url='/api/bookings/'+b['pnr']+'/quote'
    assert client.post(url,headers=new_user,json={'kind':'reschedule','new_flight_id':other['id']}).status_code==400
    new=client.get('/api/flights',params={'origin':'DEL','destination':'BOM','day':DAY}).json()[1]
    q=client.post(url,headers=new_user,json={'kind':'reschedule','new_flight_id':new['id']}).json();assert q['amount_due']==1250
    r=client.post('/api/actions/'+q['action_id']+'/confirm',headers=new_user,json={'confirm':True});assert r.status_code==200,r.text
    assert r.json()['flight']['id']==new['id'];assert client.get('/api/flights/'+str(f['id'])).json()['seats']==f['seats']+1
    assert client.get('/api/flights/'+str(new['id'])).json()['seats']==new['seats']-1

def test_tickets(client,new_user,admin_headers):
    t=client.post('/api/tickets',headers=new_user,json={'subject':'Wheelchair','detail':'Please help'}).json();assert t['status']=='open'
    assert client.patch('/api/admin/tickets/'+str(t['id']),headers=new_user,json={'status':'resolved'}).status_code==403
    assert client.patch('/api/admin/tickets/'+str(t['id']),headers=admin_headers,json={'status':'resolved'}).status_code==200
    assert client.get('/api/tickets',headers=new_user).json()[0]['status']=='resolved'

def test_document_ingest_and_delete(client,admin_headers,traveler):
    r=client.post('/api/admin/documents/upload',headers=admin_headers,files={'file':('test.md',b'Zebralounge vouchers are issued for test premium members.','text/markdown')});assert r.status_code==201,r.text
    i=r.json()['id'];docs=client.get('/api/admin/retrieve',params={'query':'Zebralounge vouchers'},headers=admin_headers).json();assert docs[0]['document_id']==i
    text,meta,_=chat(client,traveler,'Tell me about Zebralounge vouchers');assert 'Zebralounge' in text and meta['sources'][0]['document_id']==i
    assert client.delete('/api/admin/documents/'+str(i),headers=admin_headers).status_code==200
    assert not client.get('/api/admin/retrieve',params={'query':'Zebralounge'},headers=admin_headers).json()
    assert client.post('/api/admin/documents/upload',headers=admin_headers,files={'file':('bad.exe',b'abc')}).status_code==400
    assert client.post('/api/admin/documents/upload',headers=admin_headers,files={'file':('empty.txt',b'')}).status_code==400
    assert client.post('/api/admin/documents/upload',headers=admin_headers,files={'file':('large.txt',b'x'*(5*1024*1024+1))}).status_code==400

def test_chat_citations_and_persistence(client,traveler,new_user):
    text,meta,e=chat(client,traveler,'What is the Economy baggage allowance?');assert '15 kg' in text and '7 kg' in text and '[1]' in text;assert meta['sources'][0]['title']=='Baggage Policy'
    cid=e[0][1]['conversation_id'];history=client.get('/api/conversations/'+str(cid),headers=traveler).json();assert [m['role'] for m in history]==['user','assistant']
    assert client.get('/api/conversations/'+str(cid),headers=new_user).status_code==404
    assert client.post('/api/chat',headers=new_user,json={'message':'hello','conversation_id':cid}).status_code==404

def test_chat_action_proposal_no_mutation(client,new_user):
    b=create_booking(client,new_user);text,meta,e=chat(client,new_user,'Cancel my booking PNR '+b['pnr']);assert 'confirm' in text.lower()
    actions=[c for c in meta['cards'] if c['type']=='action'];assert len(actions)==1
    assert client.get('/api/bookings/'+b['pnr'],headers=new_user).json()['state']=='confirmed'
    assert client.post('/api/actions/'+actions[0]['action']['action_id']+'/confirm',headers=new_user,json={'confirm':True}).status_code==200

def test_chat_search_and_followup(client,traveler):
    _,meta,e=chat(client,traveler,'Find flights from Delhi to Mumbai tomorrow');assert len(meta['cards'])==2
    _,meta2,_=chat(client,traveler,'What about '+DAY+'?',e[0][1]['conversation_id']);assert meta2['cards'][0]['flight']['date']==DAY

def test_chat_unknown_and_hindi(client,traveler,new_user):
    text,meta,_=chat(client,traveler,'Quasarqubit xylophonium');assert not meta['sources'] and 'could not find' in text
    text,meta,_=chat(client,traveler,'कितना सामान ले जा सकते हैं?');assert '15 किलो' in text and meta['sources']
    text,meta,_=chat(client,new_user,'Check my booking PNR AX7B92');assert 'could not find' in text and not meta['cards']

def test_chat_ticket_is_proposal(client,new_user):
    _,meta,_=chat(client,new_user,'Connect me to a human agent');assert meta['cards'][0]['type']=='ticket'
    assert not client.get('/api/tickets',headers=new_user).json()

def test_model_settings_and_fallback(client,admin_headers,traveler,monkeypatch):
    old=client.get('/api/admin/models',headers=admin_headers).json()['settings'];assert old['model']=='demo'
    assert client.put('/api/admin/models',headers=admin_headers,json={**old,'model':'bad/provider'}).status_code==422
    assert client.put('/api/admin/models',headers=traveler,json=old).status_code==403
    def fail(*args,**kwargs): raise RuntimeError('simulated provider error')
    monkeypatch.setattr(providers,'completion',fail)
    try:
        r=client.put('/api/admin/models',headers=admin_headers,json={**old,'model':'openai/test-model','fallback':'demo'});assert r.status_code==200
        answer,meta,e=chat(client,traveler,'baggage allowance');assert '15 kg' in answer;assert next(d for t,d in e if t=='model')['fallback_used']
        client.put('/api/admin/models',headers=admin_headers,json={**old,'model':'openai/test-model','fallback':''})
        _,_,e=chat(client,traveler,'baggage');assert e[-1][1]['status']=='error'
    finally: client.put('/api/admin/models',headers=admin_headers,json=old)

def test_rate_limit(client):
    for _ in range(15): assert client.post('/api/auth/login',json={'email':'fake@example.com','password':'bad'}).status_code==401
    assert client.post('/api/auth/login',json={'email':'fake@example.com','password':'bad'}).status_code==429

def test_admin_metrics(client,admin_headers,traveler):
    chat(client,traveler,'Hello')
    o=client.get('/api/admin/overview',headers=admin_headers).json();assert o['documents']>=11;assert o['users']>=2;assert o['requests']>=1

def test_probe_and_discovery_permissions(client,admin_headers,traveler):
    assert client.post('/api/admin/models/probe',headers=traveler,json={'model':'demo'}).status_code==403
    r=client.post('/api/admin/models/probe',headers=admin_headers,json={'model':'demo'});assert r.status_code==200 and r.json()['status']=='ok'
    assert client.get('/api/admin/models/openai/discover',headers=traveler).status_code==403

def test_provider_discovery_with_mocked_catalog(client,admin_headers,monkeypatch):
    import httpx
    monkeypatch.setenv('OPENAI_API_KEY','test-key-not-real')
    original=httpx.Client.get
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'data':[{'id':'model-z'},{'id':'model-a'}]}
    def fake(self,url,*args,**kwargs):
        if url=='https://api.openai.com/v1/models':
            assert kwargs['headers']['Authorization']=='Bearer test-key-not-real'
            return Response()
        return original(self,url,*args,**kwargs)
    monkeypatch.setattr(httpx.Client,'get',fake)
    r=client.get('/api/admin/models/openai/discover',headers=admin_headers);assert r.json()['models']==['model-a','model-z']
    assert 'test-key-not-real' not in client.get('/api/admin/models',headers=admin_headers).text
