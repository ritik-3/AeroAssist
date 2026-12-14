import json,secrets,string
from datetime import date,timedelta
from fastapi import HTTPException
from sqlalchemy import select,update
from .db import Flight,Booking,Action,now,AIRPORTS,Ticket

def flight_dict(f):
    return {k:getattr(f,k) for k in ('id','number','origin','destination','date','departure','arrival','duration','price','seats','status')}
def booking_dict(db,b):
    return {'pnr':b.pnr,'passenger':b.passenger,'fare':b.fare,'state':b.state,'refund':b.refund,'flight':flight_dict(db.get(Flight,b.flight_id))}
def search(db,origin=None,destination=None,day=None):
    q=select(Flight).where(Flight.date>=date.today().isoformat(),Flight.seats>0)
    if origin: q=q.where(Flight.origin==origin.upper())
    if destination: q=q.where(Flight.destination==destination.upper())
    q=q.where(Flight.date==(day or date.today().isoformat()))
    return [flight_dict(f) for f in db.scalars(q.order_by(Flight.price,Flight.departure).limit(30))]
def owned(db,user,pnr):
    b=db.scalar(select(Booking).where(Booking.pnr==pnr.upper(),Booking.user_id==user.id))
    if not b: raise HTTPException(404,'Booking not found in your account')
    return b

def reserve(db,user,flight_id,passenger):
    f=db.get(Flight,flight_id)
    if not f or f.date<date.today().isoformat(): raise HTTPException(404,'Flight unavailable')
    if db.execute(update(Flight).where(Flight.id==flight_id,Flight.seats>0).values(seats=Flight.seats-1)).rowcount!=1: raise HTTPException(409,'Flight sold out')
    while True:
        pnr=''.join(secrets.choice(string.ascii_uppercase+string.digits) for _ in range(6))
        if not db.scalar(select(Booking).where(Booking.pnr==pnr)): break
    b=Booking(pnr=pnr,user_id=user.id,flight_id=flight_id,passenger=passenger.strip(),fare=f.price)
    db.add(b); db.commit(); return booking_dict(db,b)

def refundable(b,f):
    days=(date.fromisoformat(f.date)-date.today()).days
    fee=1500 if days>=2 else 2500
    return {'fare':b.fare,'fee':min(b.fare,fee) if days>=0 else b.fare,'refund':max(0,b.fare-fee) if days>=0 else 0,'currency':'INR'}
def quote(db,user,pnr,kind,new_flight_id=None):
    b=owned(db,user,pnr); old=db.get(Flight,b.flight_id)
    if b.state!='confirmed' or old.date<date.today().isoformat(): raise HTTPException(409,'Booking cannot be modified')
    if kind=='cancel': payload=refundable(b,old)
    elif kind=='reschedule':
        f=db.get(Flight,new_flight_id) if new_flight_id else None
        if not f or f.id==old.id or f.origin!=old.origin or f.destination!=old.destination or f.date<date.today().isoformat() or f.seats<1: raise HTTPException(400,'Select an available flight on the same route')
        payload={'new_flight_id':f.id,'new_fare':f.price,'fee':750,'fare_difference':f.price-b.fare,'amount_due':750+max(0,f.price-b.fare),'currency':'INR','flight':flight_dict(f)}
    else: raise HTTPException(400,'Unknown action')
    payload.update({'pnr':b.pnr,'version':b.version})
    a=Action(id=secrets.token_urlsafe(24),user_id=user.id,booking_id=b.id,kind=kind,payload=json.dumps(payload),expires=now()+timedelta(minutes=10)); db.add(a); db.commit()
    return {'action_id':a.id,'kind':kind,**payload,'expires_in':600}
def confirm(db,user,action_id):
    a=db.get(Action,action_id)
    if not a or a.user_id!=user.id: raise HTTPException(404,'Action not found')
    if a.used or a.expires<now(): raise HTTPException(409,'Action used or expired')
    b=db.get(Booking,a.booking_id); p=json.loads(a.payload); old=db.get(Flight,b.flight_id)
    if b.user_id!=user.id or b.state!='confirmed' or b.version!=p['version'] or old.date<date.today().isoformat(): raise HTTPException(409,'Booking changed; request a fresh quote')
    if db.execute(update(Action).where(Action.id==a.id,Action.used==0,Action.expires>=now()).values(used=1)).rowcount!=1: raise HTTPException(409,'Action already used')
    vals={'version':Booking.version+1}
    if a.kind=='cancel':
        if refundable(b,old)['refund']!=p['refund']: raise HTTPException(409,'Refund changed; request a fresh quote')
        vals.update(state='cancelled',refund=p['refund'])
    else:
        f=db.get(Flight,p['new_flight_id'])
        if not f or f.date<date.today().isoformat() or f.price!=p['new_fare']: raise HTTPException(409,'Flight changed; request a fresh quote')
        if db.execute(update(Flight).where(Flight.id==f.id,Flight.seats>0).values(seats=Flight.seats-1)).rowcount!=1: raise HTTPException(409,'Flight sold out')
        vals.update(flight_id=f.id,fare=f.price)
    if db.execute(update(Booking).where(Booking.id==b.id,Booking.version==p['version'],Booking.state=='confirmed').values(**vals)).rowcount!=1: raise HTTPException(409,'Booking changed')
    db.execute(update(Flight).where(Flight.id==old.id).values(seats=Flight.seats+1)); db.commit(); db.refresh(b)
    return booking_dict(db,b)
def ticket(db,user,subject,detail):
    t=Ticket(user_id=user.id,subject=subject[:160],detail=detail[:4000]); db.add(t); db.commit(); return {'id':t.id,'subject':t.subject,'status':t.status}
