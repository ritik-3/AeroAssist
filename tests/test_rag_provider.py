import io,json
from types import SimpleNamespace as NS
from app.rag.engine import split,feature_vector,rank_fuse,retrieve
from app.rag.loader import extract
from app.db import Session
from app import providers,agent
from app.db import User
from sqlalchemy import select
import pytest

def test_chunks_overlap():
    text=' '.join(f'token{i:04}' for i in range(300)); chunks=list(split(text,100,20));assert len(chunks)>1 and all(0<len(c)<=100 for c in chunks);assert chunks[-1].endswith('token0299')
    assert feature_vector('baggage allowance')==feature_vector('baggage allowance')
    assert rank_fuse([1,2],[2,1,3])[:2]==[1,2]

@pytest.mark.parametrize('query,title',[('Economy checked baggage allowance','Baggage Policy'),('When can I check in online?','Checkin Guidelines'),('cancellation refund fee','Cancellation Policy'),('reschedule change flight fee','Rescheduling Policy'),('can I travel with my dog?','Pet Travel Policy'),('wheelchair accessibility assistance','Special Assistance'),('passport visa travel documents','International Travel'),('loyalty points expiry','Loyalty Program'),('flight delay refreshments','Flight Delay Policy'),('seat availability and simulated payment','Fare Rules'),('lost property support ticket','Frequently Asked Questions'),('सामान कितना?','Baggage Policy')])
def test_retrieval_eval(client,query,title):
    with Session() as db:
        hits=retrieve(db,query)
        assert title in [h['title'] for h in hits],(query,[h['title'] for h in hits])

def test_text_and_docx_pdf_extract():
    from docx import Document
    from reportlab.pdfgen import canvas
    d=Document();d.add_paragraph('Sample airline policy');out=io.BytesIO();d.save(out);assert 'Sample airline policy' in extract('a.docx',out.getvalue())
    out=io.BytesIO();c=canvas.Canvas(out);c.drawString(50,750,'Flight cancellation policy');c.save();assert 'Flight cancellation policy' in extract('a.pdf',out.getvalue())
    assert extract('a.json',b'{"policy":"baggage"}')=='{"policy":"baggage"}'

@pytest.mark.parametrize('model',['openai/gpt-sol-latest','anthropic/claude-sonnet-latest','gemini/gemini-flash-latest','groq/model','deepseek/deepseek-chat','mistral/mistral-small-latest','xai/grok-latest','openrouter/vendor/model','huggingface/org/model','azure/my-deployment','bedrock/provider.model-v1:0','ollama_chat/qwen3:8b'])
def test_model_ids(model): assert providers.validate_model(model)==model

def test_mocked_cloud_function_call_and_stream(client,monkeypatch):
    calls=[]
    def fake(model,messages,**kwargs):
        calls.append((model,messages.copy(),kwargs))
        if kwargs.get('stream'):
            return iter([NS(choices=[NS(delta=NS(content='Economy allows '))],usage=None),NS(choices=[NS(delta=NS(content='15 kg checked baggage [1].'))],usage=NS(total_tokens=17))])
        if len(calls)==1:
            return NS(choices=[NS(message=NS(content=None,tool_calls=[NS(id='tool1',function=NS(name='search_knowledge',arguments=json.dumps({'query':'baggage allowance'}))) ]))],usage=NS(total_tokens=11))
        return NS(choices=[NS(message=NS(content='answer',tool_calls=[]))],usage=NS(total_tokens=12))
    monkeypatch.setattr(providers,'completion',fake)
    with Session() as db:
        u=db.scalar(select(User).where(User.email=='traveler@aero.test'))
        meta,chunks,usage=agent.cloud_answer(db,u,'baggage?',[],providers.settings(db),'openai/mock')
        assert ''.join(chunks)=='Economy allows 15 kg checked baggage [1].';assert meta['sources'][0]['title']=='Baggage Policy';assert usage['tokens']==40
        assert any(m['role']=='tool' for m in calls[-1][1]);assert not any(t['function']['name']=='cancel_booking' for t in agent.TOOLS)

def test_tool_ownership_and_unknown_tool(client):
    from app.auth import hash_password
    import uuid
    with Session() as db:
        u=User(email=uuid.uuid4().hex+'@test.example',name='other',password=hash_password('testpass123!'),role='customer');db.add(u);db.commit()
        meta={'sources':[],'cards':[]};cfg=providers.settings(db)
        assert 'error' in agent.dispatch(db,u,'get_booking',{'pnr':'AX7B92'},cfg,meta)
        assert 'error' in agent.dispatch(db,u,'cancel_booking',{'pnr':'AX7B92'},cfg,meta)
        assert not meta['cards']
