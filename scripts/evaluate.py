"""Run the local retrieval benchmark against a new isolated knowledge base."""
import os,sys,tempfile,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
CASES=[('Economy checked baggage allowance','Baggage Policy'),('When can I check in online?','Checkin Guidelines'),('cancellation refund fee','Cancellation Policy'),('reschedule change flight fee','Rescheduling Policy'),('can I travel with my dog?','Pet Travel Policy'),('wheelchair accessibility assistance','Special Assistance'),('passport visa travel documents','International Travel'),('loyalty points expiry','Loyalty Program'),('flight delay refreshments','Flight Delay Policy'),('seat availability and simulated payment','Fare Rules'),('lost property support ticket','Frequently Asked Questions'),('सामान कितना?','Baggage Policy')]
with tempfile.TemporaryDirectory(prefix='aero-eval-') as temp:
    os.environ.update(DATABASE_URL='sqlite:///'+str(Path(temp)/'eval.db'),DEMO_MODE='true',EMBEDDING_MODEL='hash',QDRANT_URL='',RERANKER_MODEL='',REDIS_URL='',LLM_MODEL='demo')
    from app.db import initialize,Session,engine
    from app.rag.engine import retrieve
    initialize(); rows=[]; start=time.perf_counter()
    with Session() as db:
        for query,expected in CASES:
            ts=time.perf_counter();hits=retrieve(db,query,k=3);titles=[h['title'] for h in hits];rows.append({'query':query,'expected':expected,'top3':titles,'hit_at_1':bool(titles and titles[0]==expected),'hit_at_3':expected in titles,'latency_ms':round((time.perf_counter()-ts)*1000,2)})
    engine.dispose()
    print(json.dumps({'cases':len(rows),'hit_at_1':sum(r['hit_at_1'] for r in rows)/len(rows),'recall_at_3':sum(r['hit_at_3'] for r in rows)/len(rows),'total_ms':round((time.perf_counter()-start)*1000,2),'results':rows},ensure_ascii=False,indent=2))
