"""Check a running local demo using the real HTTP server and SSE endpoint."""
import argparse,httpx,json
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8000');args=p.parse_args()
with httpx.Client(base_url=args.url,timeout=60) as c:
    r=c.get('/api/health');r.raise_for_status();print('Health:',r.json())
    r=c.post('/api/auth/login',json={'email':'traveler@aero.test','password':'Travel123!'});r.raise_for_status();h={'Authorization':'Bearer '+r.json()['token']}
    r=c.get('/api/bookings/AX7B92',headers=h);r.raise_for_status();print('Sample booking:',r.json()['pnr'])
    chunks=[];done=False
    with c.stream('POST','/api/chat',headers=h,json={'message':'What is the Economy baggage allowance?'}) as r:
        r.raise_for_status();kind=''
        for line in r.iter_lines():
            if line.startswith('event: '):kind=line[7:]
            if line.startswith('data: '):
                data=json.loads(line[6:])
                if kind=='delta': chunks.append(data['text'])
                if kind=='done': done=data['status']=='ok'
    assert done and chunks, 'No completed chat response'
    print('Answer:', ''.join(chunks));print('HTTP smoke test: PASS')
