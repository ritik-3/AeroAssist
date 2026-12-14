from pydantic import BaseModel,Field,ConfigDict,field_validator
from datetime import date
import re
class Strict(BaseModel): model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class Login(Strict):
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=1,max_length=256)
class Register(Login):
    name:str=Field(min_length=1,max_length=100)
    password:str=Field(min_length=10,max_length=256)
    @field_validator('email')
    @classmethod
    def email_ok(cls,v):
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v): raise ValueError('Enter a valid email')
        return v.lower()
class Reserve(Strict):
    flight_id:int=Field(gt=0)
    passenger:str=Field(min_length=1,max_length=100)
    confirm:bool=False
class Quote(Strict):
    kind:str=Field(pattern='^(cancel|reschedule)$')
    new_flight_id:int|None=Field(default=None,gt=0)
class Confirm(Strict):
    confirm:bool=False
class TicketIn(Strict):
    subject:str=Field(min_length=1,max_length=160)
    detail:str=Field(min_length=1,max_length=4000)
class TicketUpdate(Strict): status:str=Field(pattern='^(open|in_progress|resolved)$')
class Chat(Strict):
    message:str=Field(min_length=1,max_length=4000)
    conversation_id:int|None=Field(default=None,gt=0)
class DocumentIn(Strict):
    title:str=Field(min_length=1,max_length=200)
    text:str=Field(min_length=1,max_length=300000)
class SettingsIn(Strict):
    model:str=Field(min_length=1,max_length=200)
    fallback:str=Field(default='',max_length=200)
    hybrid:bool=True
    rerank:bool=True
    expansion:bool=True
