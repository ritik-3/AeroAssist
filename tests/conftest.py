import os,tempfile,shutil
from pathlib import Path
import pytest

# Always use an isolated, throwaway SQLite database, never a real configured database.
TEST_ROOT=Path(tempfile.mkdtemp(prefix='aeroassist-test-'))
os.environ['DATABASE_URL']='sqlite:///'+str(TEST_ROOT/'test.db')
os.environ['DEMO_MODE']='true'
os.environ['JWT_SECRET']='test-only-secret-with-more-than-32-characters'
os.environ['LLM_MODEL']='demo'
os.environ['LLM_FALLBACK_MODEL']=''
os.environ['EMBEDDING_MODEL']='hash'
os.environ['QDRANT_URL']=''
os.environ['RERANKER_MODEL']=''
os.environ['REDIS_URL']=''
os.environ['ENABLE_LANGFUSE']='false'
from fastapi.testclient import TestClient
from app.main import app
from app.auth import _windows
from app.db import engine,Session,Setting

@pytest.fixture(scope='session')
def client():
    with TestClient(app) as c: yield c
    engine.dispose()
    shutil.rmtree(TEST_ROOT,ignore_errors=True)
@pytest.fixture(autouse=True)
def reset_limits():
    _windows.clear()
@pytest.fixture
def traveler(client):
    r=client.post('/api/auth/login',json={'email':'traveler@aero.test','password':'Travel123!'})
    assert r.status_code==200,r.text
    return {'Authorization':'Bearer '+r.json()['token']}
@pytest.fixture
def admin_headers(client):
    r=client.post('/api/auth/login',json={'email':'admin@aero.test','password':'Admin123!'})
    assert r.status_code==200,r.text
    return {'Authorization':'Bearer '+r.json()['token']}
@pytest.fixture
def new_user(client):
    import uuid
    r=client.post('/api/auth/register',json={'email':uuid.uuid4().hex+'@test.example','name':'Test passenger','password':'TestPass123!'})
    assert r.status_code==201,r.text
    return {'Authorization':'Bearer '+r.json()['token']}
