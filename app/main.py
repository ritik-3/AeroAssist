import json,time,logging,os,re
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from fastapi import FastAPI,Depends,HTTPException,Request,UploadFile,File,Query
from fastapi.responses import StreamingResponse,FileResponse,PlainTextResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select,func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DB
from .db import User,Flight,Booking,Document,Conversation,Message,Ticket,Metric,Session,get_db,initialize,AIRPORTS
from .config import ROOT,DEMO
from .auth import current_user,admin,public_user,verify_password,hash_password,issue,limited
from . import booking,providers,agent,schemas as s
from .rag.loader import extract,MAX_UPLOAD
from .rag.engine import retrieve
log=logging.getLogger(__name__)
@asynccontextmanager
async def lifespan(app):
    initialize(); yield
app=FastAPI(title='AeroAssist AI',version='1.0.0',lifespan=lifespan)
@app.middleware('http')
async def headers(request,call_next):
    length=request.headers.get('content-length')
    if length and length.isdigit() and int(length)>6*1024*1024: return JSONResponse({'detail':'Request too large'},413)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'; response.headers['X-Frame-Options']='DENY'; response.headers['Referrer-Policy']='no-referrer'
    if request.url.path.startswith('/api/'): response.headers['Cache-Control']='no-store'
    if not request.url.path.startswith(('/docs','/redoc')): response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    return response
@app.get('/api/health')
def health(db:DB=Depends(get_db)):
    db.execute(select(1)); return {'status':'ok','demo_mode':DEMO,'model':providers.settings(db)['model']}
@app.get('/api/public/config')
def public_config(): return {'demo_mode':DEMO,'airports':AIRPORTS,'today':date.today().isoformat()}
@app.post('/api/auth/register',status_code=201)
def register(data:s.Register,request:Request,db:DB=Depends(get_db)):
    limited(request,'register',10,300)
    u=User(email=data.email.lower(),name=data.name,password=hash_password(data.password),role='customer'); db.add(u)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409,'Email already registered')
    return {'token':issue(u),'user':public_user(u)}
@app.post('/api/auth/login')
def login(data:s.Login,request:Request,db:DB=Depends(get_db)):
    limited(request,'login',15,60); u=db.scalar(select(User).where(User.email==data.email.lower()))
    if not u or not verify_password(u.password,data.password): raise HTTPException(401,'Invalid email or password')
    return {'token':issue(u),'user':public_user(u)}
@app.get('/api/auth/me')
def me(user:User=Depends(current_user)): return public_user(user)
@app.get('/api/flights')
def flights(origin:str|None=Query(default=None,min_length=3,max_length=3),destination:str|None=Query(default=None,min_length=3,max_length=3),day:date|None=None,db:DB=Depends(get_db)):
    if origin and origin.upper() not in AIRPORTS or destination and destination.upper() not in AIRPORTS: raise HTTPException(400,'Unknown airport')
    return booking.search(db,origin,destination,day.isoformat() if day else None)
@app.get('/api/flights/{fid}')
def flight_detail(fid:int,db:DB=Depends(get_db)):
    f=db.get(Flight,fid)
    if not f: raise HTTPException(404,'Flight not found')
    return booking.flight_dict(f)
@app.get('/api/flight-status')
def flight_status(number:str=Query(pattern=r'^AE\d{3}$'),day:date=Query(),db:DB=Depends(get_db)):
    f=db.scalar(select(Flight).where(Flight.number==number,Flight.date==day.isoformat()))
    if not f: raise HTTPException(404,'Flight not found')
    return booking.flight_dict(f)
@app.post('/api/bookings',status_code=201)
def reserve(data:s.Reserve,request:Request,user:User=Depends(current_user),db:DB=Depends(get_db)):
    limited(request,'reserve',30)
    if not data.confirm: raise HTTPException(400,'Explicit booking confirmation required')
    return booking.reserve(db,user,data.flight_id,data.passenger)
@app.get('/api/bookings')
def bookings(user:User=Depends(current_user),db:DB=Depends(get_db)):
    return [booking.booking_dict(db,b) for b in db.scalars(select(Booking).where(Booking.user_id==user.id).order_by(Booking.id.desc()).limit(100))]
@app.get('/api/bookings/{pnr}')
def get_booking(pnr:str,user:User=Depends(current_user),db:DB=Depends(get_db)): return booking.booking_dict(db,booking.owned(db,user,pnr))
@app.get('/api/bookings/{pnr}/itinerary')
def itinerary(pnr:str,user:User=Depends(current_user),db:DB=Depends(get_db)):
    b=booking.booking_dict(db,booking.owned(db,user,pnr)); f=b['flight']; text=f"AEROASSIST | SIMULATED ITINERARY\nBooking: {b['pnr']}\nPassenger: {b['passenger']}\nStatus: {b['state']}\nFlight: {f['number']}\nRoute: {f['origin']} to {f['destination']}\nDate: {f['date']}\nDeparture: {f['departure']} IST\nArrival: {f['arrival']} IST\nFare: INR {b['fare']}\nRefund: INR {b['refund']}\nNot valid for travel. No payment processed.\n"
    return PlainTextResponse(text,headers={'Content-Disposition':f'attachment; filename="itinerary-{b["pnr"]}.txt"'})
@app.post('/api/bookings/{pnr}/quote')
def quote(pnr:str,data:s.Quote,request:Request,user:User=Depends(current_user),db:DB=Depends(get_db)):
    limited(request,'quote',60); return booking.quote(db,user,pnr,data.kind,data.new_flight_id)
@app.post('/api/actions/{action_id}/confirm')
def confirm(action_id:str,data:s.Confirm,request:Request,user:User=Depends(current_user),db:DB=Depends(get_db)):
    limited(request,'confirm',40)
    if not data.confirm: raise HTTPException(400,'Explicit confirmation required')
    return booking.confirm(db,user,action_id)
@app.post('/api/tickets',status_code=201)
def create_ticket(data:s.TicketIn,request:Request,user:User=Depends(current_user),db:DB=Depends(get_db)):
    limited(request,'tickets',20); return booking.ticket(db,user,data.subject,data.detail)
@app.get('/api/tickets')
def tickets(user:User=Depends(current_user),db:DB=Depends(get_db)):
    return [{'id':t.id,'subject':t.subject,'detail':t.detail,'status':t.status} for t in db.scalars(select(Ticket).where(Ticket.user_id==user.id).order_by(Ticket.id.desc()).limit(100))]
def conversation(db,user,cid):
    c=db.get(Conversation,cid)
    if not c or c.user_id!=user.id: raise HTTPException(404,'Conversation not found')
    return c
@app.get('/api/conversations')
def conversations(user:User=Depends(current_user),db:DB=Depends(get_db)):
    return [{'id':c.id,'title':c.title,'created':c.created.isoformat()} for c in db.scalars(select(Conversation).where(Conversation.user_id==user.id).order_by(Conversation.id.desc()).limit(100))]
def messages(db,cid): return [{'id':m.id,'role':m.role,'content':m.content,**json.loads(m.meta)} for m in db.scalars(select(Message).where(Message.conversation_id==cid).order_by(Message.id))]
@app.get('/api/conversations/{cid}')
def history(cid:int,user:User=Depends(current_user),db:DB=Depends(get_db)):
    conversation(db,user,cid); return messages(db,cid)
def sse(kind,data): return 'event: '+kind+'\ndata: '+json.dumps(data,ensure_ascii=False)+'\n\n'
@app.post('/api/chat')
def chat(data:s.Chat,request:Request,user:User=Depends(current_user),db:DB=Depends(get_db)):
    limited(request,'chat',40); uid=user.id
    if data.conversation_id: c=conversation(db,user,data.conversation_id)
    else: c=Conversation(user_id=uid,title=data.message[:90]); db.add(c); db.flush()
    cid=c.id; prior=list(reversed([{'role':m.role,'content':m.content} for m in db.scalars(select(Message).where(Message.conversation_id==cid).order_by(Message.id.desc()).limit(12))])); db.add(Message(conversation_id=cid,role='user',content=data.message)); cfg=providers.settings(db); db.commit()
    def generate():
        start=time.monotonic(); model=cfg['model']; answer=''; meta={'sources':[],'cards':[]}; tokens=0; cost_usd=None; status='ok'
        yield sse('start',{'conversation_id':cid,'requested_model':model})
        with Session() as work:
            u=work.get(User,uid)
            try:
                candidates=list(dict.fromkeys([m for m in (model,cfg['fallback']) if m])); last=None
                for m in candidates:
                    try:
                        model=m
                        if m=='demo':
                            r=agent.demo_answer(work,u,data.message,prior,cfg); meta={'sources':r['sources'],'cards':r['cards']}; chunks=iter(re.findall(r'\S+\s*|\s+',r['answer'])); usage={'tokens':0,'streaming':False,'cost_usd':0.0}
                        else: meta,chunks,usage=agent.cloud_answer(work,u,data.message,prior,cfg,m)
                        # Pull first token before committing to a model, permitting fallback on initial failure.
                        first=next(chunks,''); break
                    except Exception as e:
                        last=e; work.rollback(); log.warning('Model initialization failed: %s',type(e).__name__)
                else: raise RuntimeError('All configured models failed') from last
                yield sse('model',{'model':model,'fallback_used':model!=cfg['model'],'provider_streaming':usage['streaming']})
                if first: answer+=first; yield sse('delta',{'text':first})
                for chunk in chunks:
                    if len(answer)+len(chunk)>24000: break
                    answer+=chunk; yield sse('delta',{'text':chunk})
                tokens=usage['tokens']; cost_usd=usage.get('cost_usd')
                if not answer.strip(): answer='No response was returned. Please try again.'; yield sse('delta',{'text':answer})
                yield sse('details',meta)
            except Exception as e:
                work.rollback(); status='error'; log.warning('Chat failure: %s',type(e).__name__)
                meta={'sources':[],'cards':[]}; msg='The configured AI service could not complete this request. Try again or ask an administrator to check the provider settings.'
                if not answer: answer=msg; yield sse('delta',{'text':msg})
                yield sse('error',{'message':msg})
            finally:
                # Persist result independently of the request session; do not store provider secrets or raw exceptions.
                elapsed=int((time.monotonic()-start)*1000)
                if answer:
                    work.add(Message(conversation_id=cid,role='assistant',content=answer,meta=json.dumps({**meta,'model':model,'status':status},ensure_ascii=False)))
                work.add(Metric(model=model[:200],latency_ms=elapsed,tokens=tokens,cost_usd=cost_usd,status=status)); work.commit()
        yield sse('done',{'conversation_id':cid,'status':status,'latency_ms':elapsed,'tokens':tokens,'cost_usd':cost_usd})
    return StreamingResponse(generate(),media_type='text/event-stream',headers={'X-Accel-Buffering':'no','Cache-Control':'no-cache, no-store'})
@app.get('/api/admin/overview')
def overview(_:User=Depends(admin),db:DB=Depends(get_db)):
    count=lambda cls: db.scalar(select(func.count()).select_from(cls))
    rows=list(db.scalars(select(Metric).order_by(Metric.id.desc()).limit(200))); models={}
    for m in rows: models[m.model]=models.get(m.model,0)+1
    return {'users':count(User),'bookings':count(Booking),'documents':count(Document),'conversations':count(Conversation),'tickets':count(Ticket),'requests':count(Metric),'tokens':sum(m.tokens for m in rows),'cost_usd':round(sum(m.cost_usd or 0 for m in rows),6),'priced_requests':sum(m.cost_usd is not None for m in rows),'avg_latency_ms':round(sum(m.latency_ms for m in rows)/max(1,len(rows))),'success_rate':round(100*sum(m.status=='ok' for m in rows)/max(1,len(rows)),1),'models':models,'recent':[{'model':m.model,'latency_ms':m.latency_ms,'tokens':m.tokens,'cost_usd':m.cost_usd,'status':m.status,'created':m.created.isoformat()} for m in rows[:20]]}
@app.get('/api/admin/documents')
def documents(_:User=Depends(admin),db:DB=Depends(get_db)):
    return [{'id':d.id,'title':d.title,'chars':len(d.text),'created':d.created.isoformat()} for d in db.scalars(select(Document).order_by(Document.id))]
@app.get('/api/admin/documents/{did}')
def document(did:int,_:User=Depends(admin),db:DB=Depends(get_db)):
    d=db.get(Document,did)
    if not d: raise HTTPException(404,'Document not found')
    return {'id':d.id,'title':d.title,'text':d.text}
@app.post('/api/admin/documents',status_code=201)
def add_document(data:s.DocumentIn,_:User=Depends(admin),db:DB=Depends(get_db)):
    if db.scalar(select(func.count()).select_from(Document))>=100: raise HTTPException(409,'Demo knowledge base limit: 100 documents')
    d=Document(title=data.title,text=data.text); db.add(d); db.commit(); return {'id':d.id,'title':d.title}
@app.post('/api/admin/documents/upload',status_code=201)
def upload(file:UploadFile=File(...),_:User=Depends(admin),db:DB=Depends(get_db)):
    try: text=extract(file.filename or '',file.file.read(MAX_UPLOAD+1))
    except Exception as e: raise HTTPException(400,str(e) if isinstance(e,ValueError) else 'Could not extract supported text')
    finally: file.file.close()
    return add_document(s.DocumentIn(title=Path(file.filename or 'Document').name[:200],text=text),_,db)
@app.delete('/api/admin/documents/{did}')
def delete_document(did:int,_:User=Depends(admin),db:DB=Depends(get_db)):
    d=db.get(Document,did)
    if not d: raise HTTPException(404,'Document not found')
    db.delete(d); db.commit(); return {'deleted':True}
@app.get('/api/admin/retrieve')
def retrieval(query:str=Query(min_length=1,max_length=1000),_:User=Depends(admin),db:DB=Depends(get_db)):
    cfg=providers.settings(db); return retrieve(db,query,hybrid=cfg['hybrid'],rerank=cfg['rerank'],expansion=cfg['expansion'])
@app.get('/api/admin/models')
def models(_:User=Depends(admin),db:DB=Depends(get_db)): return {**providers.catalog(),'settings':providers.settings(db)}
@app.put('/api/admin/models')
def update_models(data:s.SettingsIn,_:User=Depends(admin),db:DB=Depends(get_db)): return providers.save_settings(db,data.model_dump())
@app.post('/api/admin/models/probe')
def probe(data:s.SettingsIn,request:Request,_:User=Depends(admin)):
    limited(request,'probe',5); model=providers.validate_model(data.model); start=time.monotonic()
    if model=='demo': return {'model':model,'status':'ok','latency_ms':0,'note':'Offline demo does not call a provider'}
    try:
        response=providers.completion(model,[{'role':'user','content':'Reply with OK only.'}],stream=False,max_tokens=32)
        return {'model':model,'status':'ok','latency_ms':int((time.monotonic()-start)*1000),'note':'Provider responded; tool/stream capabilities not proven'}
    except Exception: raise HTTPException(502,'Provider probe failed; check credentials, exact model ID and compatibility')
@app.get('/api/admin/models/{provider}/discover')
def discover(provider:str,request:Request,_:User=Depends(admin)):
    limited(request,'discover',10); return providers.discover(provider)
@app.get('/api/admin/conversations')
def admin_conversations(_:User=Depends(admin),db:DB=Depends(get_db)):
    # Metadata only by default; no cross-account transcript export in demo.
    return [{'id':c.id,'title':c.title,'user_id':c.user_id,'created':c.created.isoformat()} for c in db.scalars(select(Conversation).order_by(Conversation.id.desc()).limit(100))]
@app.get('/api/admin/tickets')
def admin_tickets(_:User=Depends(admin),db:DB=Depends(get_db)):
    return [{'id':t.id,'user_id':t.user_id,'subject':t.subject,'detail':t.detail,'status':t.status} for t in db.scalars(select(Ticket).order_by(Ticket.id.desc()).limit(100))]
@app.patch('/api/admin/tickets/{tid}')
def update_ticket(tid:int,data:s.TicketUpdate,_:User=Depends(admin),db:DB=Depends(get_db)):
    t=db.get(Ticket,tid)
    if not t: raise HTTPException(404,'Ticket not found')
    t.status=data.status; db.commit(); return {'id':t.id,'status':t.status}
app.mount('/assets',StaticFiles(directory=ROOT/'frontend'),name='assets')
@app.get('/',include_in_schema=False)
@app.get('/{page}',include_in_schema=False)
@app.get('/admin/{section}',include_in_schema=False)
def frontend(page:str='',section:str=''):
    if page and page not in {'flights','checkout','my-bookings','flight-status','support','login','admin','tickets'}: raise HTTPException(404,'Page not found')
    return FileResponse(ROOT/'frontend'/'index.html')
