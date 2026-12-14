import jwt, time, threading
from collections import defaultdict, deque
from argon2 import PasswordHasher
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from .db import User, get_db
from .config import SECRET
hasher=PasswordHasher(time_cost=2,memory_cost=19456,parallelism=1)
bearer=HTTPBearer(auto_error=False)
def hash_password(password): return hasher.hash(password)
def verify_password(stored,password):
    try: return hasher.verify(stored,password)
    except Exception: return False

def issue(user):
    return jwt.encode({'sub':str(user.id),'iat':int(time.time()),'exp':int(time.time())+3600,'type':'access','iss':'aeroassist'},SECRET,algorithm='HS256')
def current_user(token:HTTPAuthorizationCredentials|None=Depends(bearer),db:Session=Depends(get_db)):
    try:
        data=jwt.decode(token.credentials,SECRET,algorithms=['HS256'],issuer='aeroassist',options={'require':['exp','sub','type','iss']})
        if data['type']!='access': raise ValueError()
        user=db.get(User,int(data['sub']))
        if not user: raise ValueError()
        return user
    except Exception: raise HTTPException(401,'Please sign in again',headers={'WWW-Authenticate':'Bearer'})
def admin(user:User=Depends(current_user)):
    if user.role!='admin': raise HTTPException(403,'Administrator access required')
    return user

def public_user(u): return {'id':u.id,'name':u.name,'email':u.email,'role':u.role}
_lock=threading.Lock(); _windows=defaultdict(deque)
def limited(request:Request, bucket:str, limit:int, seconds:int=60):
    import os, hashlib
    key=(bucket,request.client.host if request.client else 'unknown'); t=time.monotonic()
    if os.getenv('REDIS_URL'):
        import redis
        r=redis.Redis.from_url(os.environ['REDIS_URL'],socket_timeout=2)
        k='aero:limit:'+hashlib.sha256(str(key).encode()).hexdigest()+':'+str(int(time.time()//seconds))
        with r.pipeline(transaction=True) as p: n,_=p.incr(k).expire(k,seconds*2).execute()
        if n>limit: raise HTTPException(429,'Too many requests. Try again shortly.')
        return
    with _lock:
        if len(_windows)>10000:
            for old,q in list(_windows.items()):
                if not q or q[-1]<t-3600: _windows.pop(old,None)
            if len(_windows)>10000: raise HTTPException(429,'Server is busy')
        q=_windows[key]
        while q and q[0]<=t-seconds: q.popleft()
        if len(q)>=limit: raise HTTPException(429,'Too many requests. Try again shortly.')
        q.append(t)
