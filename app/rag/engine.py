"""Adapted hybrid retrieval: original hashed sparse representation, chunking and RRF design.
Offline default is true BM25 + deterministic hashed word/character features, not a neural embedder.
"""
import os, re, math, hashlib, threading
from collections import Counter
from functools import lru_cache
from sqlalchemy import select
from ..db import Document
from .sparse import tokenize, build_sparse_vector

ALIASES={'luggage':'baggage','bags':'baggage','bag':'baggage','suitcase':'baggage','cancelled':'cancellation','cancel':'cancellation','refunds':'refund','reschedule':'rescheduling','change':'rescheduling','wheelchair':'assistance','dog':'pets','cat':'pets','check-in':'checkin','boarding':'checkin','delay':'delays','late':'delays','सामान':'baggage','बैगेज':'baggage','रद्द':'cancellation','रिफंड':'refund','बदलना':'rescheduling','चेक':'checkin','देरी':'delays','पालतू':'pets'}
def expand(text):
    q=text.lower()
    for a,b in ALIASES.items():
        if re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)',q) or (not a.isascii() and a in q): q+=' '+b
    return q

def split(text,size=800,overlap=160):
    if not 0<=overlap<size: raise ValueError('Invalid chunk overlap')
    text=text.strip(); start=0
    while start<len(text):
        end=min(start+size,len(text))
        if end<len(text):
            boundary=max(text.rfind('\n',start+size//2,end),text.rfind(' ',start+size//2,end))
            if boundary>start+overlap: end=boundary
        yield text[start:end].strip()
        if end==len(text): break
        start=end-overlap

def feature_vector(text,dim=384):
    out=[0.0]*dim
    for t in tokenize(expand(text)):
        for f in [t]+[t[i:i+3] for i in range(max(0,len(t)-2))]:
            h=int.from_bytes(hashlib.blake2b(f.encode(),digest_size=8).digest(),'big'); out[h%dim]+=(1 if h>>63 else -1)*(1 if f==t else .25)
    norm=math.sqrt(sum(v*v for v in out)) or 1
    return [v/norm for v in out]
@lru_cache(maxsize=2)
def neural(name):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name,trust_remote_code=False)
def embed(texts):
    name=os.getenv('EMBEDDING_MODEL','hash')
    if name=='hash': return [feature_vector(t) for t in texts]
    if name.startswith(('openai/','gemini/')):
        from litellm import embedding
        return [d['embedding'] for d in embedding(model=name,input=texts).data]
    return neural(name).encode(texts,normalize_embeddings=True).tolist()
@lru_cache(maxsize=1)
def reranker(name):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(name,trust_remote_code=False)

def rank_fuse(*rankings):
    scores=Counter()
    for ranking in rankings:
        for rank,i in enumerate(ranking): scores[i]+=1/(60+rank+1)
    return sorted(scores,key=lambda i:(-scores[i],i))

class Index:
    def __init__(self,docs,signature):
        self.chunks=[]; self.signature=signature
        for d in docs:
            for i,text in enumerate(split(d.text)):
                if text: self.chunks.append({'document_id':d.id,'title':d.title,'chunk':i+1,'text':text})
        self.texts=[c['title']+' '+c['text'] for c in self.chunks]
        self.counts=[Counter(tokenize(expand(t))) for t in self.texts]
        self.df=Counter(t for c in self.counts for t in c)
        self.avg=sum(map(lambda c:sum(c.values()),self.counts))/max(1,len(self.counts)) or 1
        self.vectors=embed(self.texts) if self.texts else []
        self.client=None
        if self.vectors and os.getenv('QDRANT_URL'): self.setup_qdrant()
    def setup_qdrant(self):
        from qdrant_client import QdrantClient, models as m
        self.client=QdrantClient(url=os.environ['QDRANT_URL'],api_key=os.getenv('QDRANT_API_KEY') or None,timeout=15)
        self.collection='aeroassist_'+self.signature[:24]
        # Versioned snapshots; never drop or overwrite an unrelated collection.
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(self.collection,vectors_config={'dense':m.VectorParams(size=len(self.vectors[0]),distance=m.Distance.COSINE)},sparse_vectors_config={'sparse':m.SparseVectorParams()})
            points=[]
            for i,(t,v) in enumerate(zip(self.texts,self.vectors)):
                ids,vals=build_sparse_vector(t); vectors={'dense':v}
                if ids: vectors['sparse']=m.SparseVector(indices=ids,values=vals)
                points.append(m.PointStruct(id=i,vector=vectors,payload={'document_id':self.chunks[i]['document_id']}))
            self.client.upsert(self.collection,points,wait=True)
    def search(self,q,k=3,hybrid=True,rerank=True,expansion=True):
        if not self.chunks: return []
        eq=expand(q) if expansion else q
        tokens=set(tokenize(eq)); n=len(self.counts); qv=embed([eq])[0]
        def bm(c):
            length=sum(c.values()); return sum(math.log(1+(n-self.df[t]+.5)/(self.df[t]+.5))*c[t]*2.5/(c[t]+1.5*(.25+.75*length/self.avg)) for t in tokens if c[t])
        sparse=[bm(c) for c in self.counts]
        norm=math.sqrt(sum(v*v for v in qv)) or 1
        dense=[sum(a*b for a,b in zip(qv,v))/(norm*(math.sqrt(sum(x*x for x in v)) or 1)) for v in self.vectors]
        eligible=[i for i in range(n) if sparse[i]>0 or (os.getenv('EMBEDDING_MODEL','hash')!='hash' and dense[i]>.40)]
        if not eligible: return []
        # Prevent random hash matches and generic single-token answers in offline mode.
        dense_rank=sorted(eligible,key=lambda i:-dense[i])[:30]
        sparse_rank=sorted((i for i in eligible if sparse[i]>0),key=lambda i:-sparse[i])[:30]
        if self.client:
            from qdrant_client import models as m
            if hybrid:
                ids,vals=build_sparse_vector(eq); pf=[m.Prefetch(query=qv,using='dense',limit=30)]
                if ids: pf.append(m.Prefetch(query=m.SparseVector(indices=ids,values=vals),using='sparse',limit=30))
                hits=self.client.query_points(self.collection,prefetch=pf,query=m.FusionQuery(fusion=m.Fusion.RRF),limit=30).points
            else: hits=self.client.query_points(self.collection,query=qv,using='dense',limit=30).points
            ranked=[int(h.id) for h in hits if int(h.id) in eligible]
        else: ranked=rank_fuse(sparse_rank,dense_rank) if hybrid else dense_rank
        if rerank and ranked:
            model=os.getenv('RERANKER_MODEL')
            if model:
                scores=reranker(model).predict([(q,self.texts[i]) for i in ranked]); ranked=[i for _,i in sorted(zip(scores,ranked),reverse=True)]
            else:
                # Lightweight rerank by BM25 and phrase coverage (not a cross-encoder).
                ranked.sort(key=lambda i:-(sparse[i]+max(0,dense[i])*.5))
        return [{**self.chunks[i],'score':round(sparse[i] if hybrid else dense[i],3)} for i in ranked[:k]]

_lock=threading.Lock(); _cached=None
def retrieve(db,query,k=3,**kwargs):
    global _cached
    docs=list(db.scalars(select(Document).order_by(Document.id)))
    signature=hashlib.sha256((os.getenv('EMBEDDING_MODEL','hash')+'|'+os.getenv('QDRANT_URL','')+'|'+str([(d.id,d.title,d.text) for d in docs])).encode()).hexdigest()
    with _lock:
        if _cached is None or _cached.signature!=signature: _cached=Index(docs,signature)
        idx=_cached
    return idx.search(query,k,**kwargs)
