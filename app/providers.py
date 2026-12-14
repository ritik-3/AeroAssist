"""Provider adapter: model IDs are not hardcoded to release dates. LiteLLM is optional."""
import os, re
from fastapi import HTTPException
from .db import Setting
PROVIDERS={
 'openai':('OpenAI','OPENAI_API_KEY'), 'gemini':('Google Gemini','GEMINI_API_KEY'),
 'anthropic':('Anthropic Claude','ANTHROPIC_API_KEY'), 'groq':('Groq','GROQ_API_KEY'),
 'deepseek':('DeepSeek','DEEPSEEK_API_KEY'), 'mistral':('Mistral','MISTRAL_API_KEY'),
 'xai':('xAI','XAI_API_KEY'), 'openrouter':('OpenRouter','OPENROUTER_API_KEY'),
 'huggingface':('Hugging Face','HUGGINGFACE_API_KEY'), 'azure':('Azure OpenAI','AZURE_API_KEY'),
 'bedrock':('AWS Bedrock',None), 'ollama_chat':('Ollama (local)',None),
}
# Examples are suggestions, not guaranteed availability. Discover from authenticated providers.
SUGGESTIONS={'openai':['gpt-sol-latest','gpt-mini-latest'],'gemini':['gemini-flash-latest','gemini-pro-latest'],'anthropic':['claude-sonnet-latest','claude-haiku-latest','claude-opus-latest'],'deepseek':['deepseek-chat'],'mistral':['mistral-small-latest'],'xai':['grok-latest'],'ollama_chat':['qwen3:8b','llama3.2']}
# Model IDs can include namespaced OpenRouter/Hugging Face IDs and deployment IDs.
def validate_model(model):
    if model=='demo': return model
    prefix,sep,rest=model.partition('/')
    if not sep or prefix not in PROVIDERS or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./:@+\-]{0,179}',rest) or '..' in rest: raise HTTPException(422,'Use a supported provider/model ID')
    return model

def settings(db):
    def val(key,default):
        row=db.get(Setting,key); return row.value if row else default
    return {'model':val('model',os.getenv('LLM_MODEL','demo')),'fallback':val('fallback',os.getenv('LLM_FALLBACK_MODEL','')),'hybrid':val('hybrid','true')=='true','rerank':val('rerank','true')=='true','expansion':val('expansion','true')=='true'}
def save_settings(db,payload):
    validate_model(payload['model'])
    if payload['fallback']: validate_model(payload['fallback'])
    for k,v in payload.items(): db.merge(Setting(key=k,value=str(v).lower() if isinstance(v,bool) else v))
    db.commit(); return settings(db)
def catalog():
    import importlib.util
    installed=importlib.util.find_spec('litellm') is not None
    return {'gateway_installed':installed,'providers':[{'id':k,'name':v[0],'configured':bool(os.getenv(v[1])) if v[1] else k=='ollama_chat' or bool(os.getenv('AWS_REGION_NAME') or os.getenv('AWS_DEFAULT_REGION')),'examples':SUGGESTIONS.get(k,[])} for k,v in PROVIDERS.items()]}
def options(model):
    validate_model(model); prefix=model.split('/')[0]; kwargs={}
    if prefix=='ollama_chat': kwargs['api_base']=os.getenv('OLLAMA_API_BASE','http://localhost:11434')
    return kwargs

def discover(provider):
    """Catalog for selected providers: actual account-visible model IDs via official list endpoints."""
    import httpx
    if provider not in PROVIDERS: raise HTTPException(404,'Unknown provider')
    key=PROVIDERS[provider][1]; token=os.getenv(key,'') if key else ''
    urls={'openai':'https://api.openai.com/v1/models','gemini':'https://generativelanguage.googleapis.com/v1beta/models','anthropic':'https://api.anthropic.com/v1/models','groq':'https://api.groq.com/openai/v1/models','deepseek':'https://api.deepseek.com/models','mistral':'https://api.mistral.ai/v1/models','xai':'https://api.x.ai/v1/models','openrouter':'https://openrouter.ai/api/v1/models'}
    if provider=='ollama_chat': url=os.getenv('OLLAMA_API_BASE','http://localhost:11434').rstrip('/')+'/api/tags'; headers={}
    elif provider in urls:
        if not token: raise HTTPException(400,'Configure the provider API key on the server first')
        url=urls[provider]; headers={'Authorization':'Bearer '+token}
        if provider=='anthropic': headers={'x-api-key':token,'anthropic-version':'2023-06-01'}
        if provider=='gemini': headers={'x-goog-api-key':token}
    else: raise HTTPException(400,'Enter the model/deployment ID manually for this provider')
    try:
        with httpx.Client(timeout=15,follow_redirects=False) as client:
            response=client.get(url,headers=headers); response.raise_for_status(); data=response.json()
            if provider=='gemini': ids=[m['name'].removeprefix('models/') for m in data.get('models',[]) if 'generateContent' in m.get('supportedGenerationMethods',[])]
            elif provider=='ollama_chat': ids=[m['name'] for m in data.get('models',[])]
            else: ids=[m['id'] for m in data.get('data',[])]
        return {'models':sorted(set(ids))[:500],'note':'First page of provider catalog; some IDs may not support chat or tools.'}
    except Exception: raise HTTPException(502,'Provider model discovery failed; check credentials and network')

def completion(model,messages,**kwargs):
    import litellm
    # Never turn on verbose prompt/key logging. Optional opt-in tracing.
    if os.getenv('ENABLE_LANGFUSE','false').lower()=='true': litellm.success_callback=['langfuse']; litellm.failure_callback=['langfuse']
    return litellm.completion(model=model,messages=messages,timeout=40,num_retries=0,**options(model),**kwargs)


def estimated_cost(model, response):
    """Return SDK-reported cost or catalog estimate, only when usage is available."""
    try:
        hidden=getattr(response,'_hidden_params',{}) or {}
        if hidden.get('response_cost') is not None: return float(hidden['response_cost'])
        u=getattr(response,'usage',None)
        if not u or getattr(u,'prompt_tokens',None) is None or getattr(u,'completion_tokens',None) is None: return None
        from litellm import cost_per_token
        a,b=cost_per_token(model=model,prompt_tokens=u.prompt_tokens,completion_tokens=u.completion_tokens)
        return float(a+b)
    except Exception: return None
