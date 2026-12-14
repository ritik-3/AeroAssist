from datetime import datetime, timezone, date, timedelta
from pathlib import Path
from sqlalchemy import create_engine, String, Integer, Float, Text, DateTime, ForeignKey, UniqueConstraint, select, event
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from .config import DB_URL, ROOT, DEMO

def now(): return datetime.now(timezone.utc).replace(tzinfo=None)
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__='users'
    id: Mapped[int]=mapped_column(primary_key=True)
    email: Mapped[str]=mapped_column(String(254),unique=True)
    name: Mapped[str]=mapped_column(String(100))
    password: Mapped[str]=mapped_column(String(255))
    role: Mapped[str]=mapped_column(String(20),default='customer')
class Flight(Base):
    __tablename__='flights'
    id: Mapped[int]=mapped_column(primary_key=True)
    number: Mapped[str]=mapped_column(String(12))
    origin: Mapped[str]=mapped_column(String(3))
    destination: Mapped[str]=mapped_column(String(3))
    date: Mapped[str]=mapped_column(String(10),index=True)
    departure: Mapped[str]=mapped_column(String(5))
    arrival: Mapped[str]=mapped_column(String(5))
    duration: Mapped[int]=mapped_column(Integer)
    price: Mapped[int]=mapped_column(Integer)
    seats: Mapped[int]=mapped_column(Integer,default=32)
    status: Mapped[str]=mapped_column(String(30),default='On time')
    __table_args__=(UniqueConstraint('number','date'),)
class Booking(Base):
    __tablename__='bookings'
    id: Mapped[int]=mapped_column(primary_key=True)
    pnr: Mapped[str]=mapped_column(String(6),unique=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    flight_id: Mapped[int]=mapped_column(ForeignKey('flights.id'))
    passenger: Mapped[str]=mapped_column(String(100))
    fare: Mapped[int]=mapped_column(Integer)
    state: Mapped[str]=mapped_column(String(20),default='confirmed')
    refund: Mapped[int]=mapped_column(Integer,default=0)
    version: Mapped[int]=mapped_column(Integer,default=0)
class Action(Base):
    __tablename__='actions'
    id: Mapped[str]=mapped_column(String(48),primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    booking_id: Mapped[int]=mapped_column(ForeignKey('bookings.id'))
    kind: Mapped[str]=mapped_column(String(20))
    payload: Mapped[str]=mapped_column(Text)
    expires: Mapped[datetime]=mapped_column(DateTime)
    used: Mapped[int]=mapped_column(Integer,default=0)
class Document(Base):
    __tablename__='documents'
    id: Mapped[int]=mapped_column(primary_key=True)
    title: Mapped[str]=mapped_column(String(200))
    text: Mapped[str]=mapped_column(Text().with_variant(LONGTEXT(),'mysql'))
    created: Mapped[datetime]=mapped_column(DateTime,default=now)
class Conversation(Base):
    __tablename__='conversations'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'),index=True)
    title: Mapped[str]=mapped_column(String(100))
    created: Mapped[datetime]=mapped_column(DateTime,default=now)
class Message(Base):
    __tablename__='messages'
    id: Mapped[int]=mapped_column(primary_key=True)
    conversation_id: Mapped[int]=mapped_column(ForeignKey('conversations.id'),index=True)
    role: Mapped[str]=mapped_column(String(16))
    content: Mapped[str]=mapped_column(Text)
    meta: Mapped[str]=mapped_column(Text,default='{}')
    created: Mapped[datetime]=mapped_column(DateTime,default=now)
class Ticket(Base):
    __tablename__='tickets'
    id: Mapped[int]=mapped_column(primary_key=True)
    user_id: Mapped[int]=mapped_column(ForeignKey('users.id'))
    subject: Mapped[str]=mapped_column(String(160))
    detail: Mapped[str]=mapped_column(Text)
    status: Mapped[str]=mapped_column(String(20),default='open')
    created: Mapped[datetime]=mapped_column(DateTime,default=now)
class Setting(Base):
    __tablename__='settings'
    key: Mapped[str]=mapped_column(String(50),primary_key=True)
    value: Mapped[str]=mapped_column(Text)
class Metric(Base):
    __tablename__='metrics'
    id: Mapped[int]=mapped_column(primary_key=True)
    model: Mapped[str]=mapped_column(String(200))
    latency_ms: Mapped[int]=mapped_column(Integer)
    tokens: Mapped[int]=mapped_column(Integer,default=0)
    cost_usd: Mapped[float|None]=mapped_column(Float,nullable=True)
    status: Mapped[str]=mapped_column(String(20))
    created: Mapped[datetime]=mapped_column(DateTime,default=now)

if DB_URL.startswith('sqlite:///') and ':memory:' not in DB_URL:
    Path(DB_URL.removeprefix('sqlite:///')).resolve().parent.mkdir(parents=True,exist_ok=True)
engine=create_engine(DB_URL, pool_pre_ping=True, connect_args={'check_same_thread':False,'timeout':30} if DB_URL.startswith('sqlite') else {})
if DB_URL.startswith('sqlite'):
    @event.listens_for(engine,'connect')
    def sqlite_options(conn, record):
        conn.execute('PRAGMA foreign_keys=ON'); conn.execute('PRAGMA busy_timeout=30000')
Session=sessionmaker(bind=engine,expire_on_commit=False)
def get_db():
    with Session() as db: yield db

AIRPORTS={'DEL':'New Delhi','BOM':'Mumbai','BLR':'Bengaluru','HYD':'Hyderabad','GOI':'Goa','IDR':'Indore','CCU':'Kolkata','MAA':'Chennai'}
ROUTES=[('DEL','BOM',130,6499),('DEL','BLR',165,7199),('BOM','GOI',75,3799),('IDR','DEL',90,4199),('BLR','HYD',75,3499),('DEL','CCU',140,5999),('BOM','BLR',105,4499),('DEL','MAA',170,7299)]
def seed_flights(db):
    today=date.today(); days=[(today+timedelta(days=i)).isoformat() for i in range(31)]
    existing=set(db.execute(select(Flight.number,Flight.date).where(Flight.date.in_(days))).all())
    for i,(a,b,dur,price) in enumerate(ROUTES):
        for rev,(origin,dest) in enumerate(((a,b),(b,a))):
            for j,dep in enumerate((480,1110)):
                number=f'AE{200+i*4+rev*2+j}'
                for day in days:
                    if (number,day) not in existing:
                        fmt=lambda m:f'{m//60%24:02d}:{m%60:02d}'
                        db.add(Flight(number=number,origin=origin,destination=dest,date=day,departure=fmt(dep),arrival=fmt(dep+dur),duration=dur,price=price+j*500,seats=32,status='Delayed 25 min' if i==2 and j==1 else 'On time'))
    db.commit()
def initialize():
    import os
    from .auth import hash_password
    Base.metadata.create_all(engine)
    with Session() as db:
        if not DEMO and db.scalar(select(User).where(User.email.in_(['traveler@aero.test','admin@aero.test']))):
            raise RuntimeError('Non-demo mode requires a fresh database without public demo accounts')
        seed_flights(db)
        accounts=[]
        if DEMO: accounts=[('traveler@aero.test','Demo traveler','Travel123!','customer'),('admin@aero.test','Demo admin','Admin123!','admin')]
        elif os.getenv('ADMIN_EMAIL') and os.getenv('ADMIN_PASSWORD'):
            if len(os.environ['ADMIN_PASSWORD'])<12: raise RuntimeError('Admin password must be at least 12 characters')
            accounts=[(os.environ['ADMIN_EMAIL'].lower(),'Administrator',os.environ['ADMIN_PASSWORD'],'admin')]
        for email,name,pw,role in accounts:
            if not db.scalar(select(User).where(User.email==email)): db.add(User(email=email,name=name,password=hash_password(pw),role=role))
        db.commit()
        if not DEMO and not db.scalar(select(User).where(User.role=='admin')):
            raise RuntimeError('Set ADMIN_EMAIL and ADMIN_PASSWORD for first startup')
        if not db.get(Setting,'knowledge_seeded'):
            for f in sorted((ROOT/'knowledge_base').glob('*.md')):
                db.add(Document(title=f.stem.replace('_',' ').title(),text=f.read_text(encoding='utf-8')))
            db.add(Setting(key='knowledge_seeded',value='yes')); db.commit()
        if DEMO:
            u=db.scalar(select(User).where(User.email=='traveler@aero.test'))
            if not db.scalar(select(Booking).where(Booking.pnr=='AX7B92')):
                f=db.scalar(select(Flight).where(Flight.number=='AE200',Flight.date==(date.today()+timedelta(days=3)).isoformat()))
                f.seats-=1; db.add(Booking(pnr='AX7B92',user_id=u.id,flight_id=f.id,passenger='Demo traveler',fare=f.price)); db.commit()
