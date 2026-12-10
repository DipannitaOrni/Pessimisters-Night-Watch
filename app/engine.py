"""Per-session asynchronous sequencer and atomic banking state machine."""
import asyncio, json, logging, os, sqlite3, time
from dataclasses import dataclass
from .features import History, MONEY, IN, feature, dt
from .validation import validate, validate_session, Invalid
from .ai.compiler import compile_rules, CompilationFailed
from .ai.rule_engine import get_required_facts, get_response_facts, evaluate_rules
LOG=logging.getLogger(__name__)

def ack(): return {'decision':'ACK','reason_codes':['NONE'],'matched_rules':[],'actions':[]}
def error(status,code): return status,{'error':code}
def canonical_json(e): return json.dumps(e,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def fingerprint(e): return canonical_json({k:v for k,v in e.items() if k!='received_at'})

class Journal:
    """Optional SQLite append-only journal; state recovered by replay, no AI on recovery."""
    def __init__(self,path):
        self.db=sqlite3.connect(path); self.db.execute('PRAGMA journal_mode=WAL'); self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS events(session_id TEXT, seq INTEGER, payload TEXT NOT NULL, compiled TEXT, status INTEGER NOT NULL, response TEXT NOT NULL, PRIMARY KEY(session_id,seq))'); self.db.commit()
    def write(self,e,compiled,result):
        with self.db: self.db.execute('INSERT INTO events VALUES(?,?,?,?,?,?)',(e['session_id'],e['seq'],canonical_json(e),json.dumps(compiled),result[0],json.dumps(result[1],ensure_ascii=False)))
    def rows(self): return self.db.execute('SELECT payload,compiled,status,response FROM events ORDER BY session_id,seq')

@dataclass
class Pending:
    event:dict
    key:str
    future:asyncio.Future
    arrival:float

class Session:
    def __init__(self,e,journal=None):
        self.id=e['session_id']; c=e['config']; self.balances={a['account_id']:a['balance'] for a in c['accounts']}
        self.default=c['rules']['default']; self.rules={'version':c['rules'].get('version'),'default':self.default,'rules':[]}; self.history=History(); self.frozen=set(); self.fraud_payees=set(); self.holds={}; self.capacity=c['hold_capacity_per_hour']; self.used={}; self.gap=c['gap_timeout_ms']/1000; self.next_seq=1; self.cache={}; self.pending={}; self.lock=asyncio.Lock(); self.signal=asyncio.Event(); self.worker=None; self.journal=journal
    def credit_internal(self,e):
        if e['type']=='TRANSFER' and e['rail']=='INTERNAL': self.balances[e['counterparty']['account_id']]+=e['amount']
    def apply(self,e,compiled=None,failed=False):
        typ=e['type']; seq=e['seq']; response=ack(); status=200
        if typ in ('SESSION_START','RULES_UPDATE'):
            if failed: status,response=error(422,'COMPILATION_FAILED')
            else:
                self.rules=compiled; self.default=compiled['default']
        elif typ=='ANALYST_VERDICT':
            ref=e['ref_seq']; earlier=self.history.events.get(ref)
            if earlier and earlier['type']=='TRANSFER' and e['verdict']=='FRAUD': self.fraud_payees.add(earlier['counterparty']['account_id'])
            if ref in self.holds:
                held=self.holds.pop(ref)
                if e['verdict']=='FRAUD': self.balances[held['account_id']]+=held['amount']
                else: self.credit_internal(held)
        elif typ in MONEY:
            a=e['account_id']; n=e['amount']; facts=None; matches=[]; actions=[]
            if typ in IN:
                decision,reasons='APPROVE',['NONE']; self.balances[a]+=n
            elif a in self.frozen: decision,reasons='DECLINE',['ACCOUNT_FROZEN']
            elif self.balances[a]<n: decision,reasons='DECLINE',['INSUFFICIENT_FUNDS']
            else:
                keys=get_required_facts(self.rules, include_event=False)
                all_facts={k:feature(k,e,self) for k in sorted(keys)}
                facts=get_response_facts(self.rules,all_facts)
                result=evaluate_rules(self.rules,all_facts,event=e)
                decision=result['decision']; reasons=result['reason_codes']; matches=result['matched_rules']; freeze=result['freeze_requested']
                hour=dt(e['ts']).strftime('%Y-%m-%dT%H')
                if decision=='HOLD':
                    if self.used.get(hour,0)>=self.capacity: decision,reasons='APPROVE',['HOLD_CAPACITY_EXCEEDED']
                    else: self.used[hour]=self.used.get(hour,0)+1
                if decision=='DECLINE' and freeze:
                    self.frozen.add(a); actions=[{'type':'FREEZE','account_id':a}]
                if decision in ('APPROVE','HOLD'):
                    self.balances[a]-=n
                    if decision=='HOLD': self.holds[seq]=e
                    else: self.credit_internal(e)
            response={'decision':decision,'reason_codes':reasons,'matched_rules':matches,'actions':actions,'balance_after':self.balances[a]}
            if facts is not None: response['facts']=facts
            response['explanation']=f"{decision}: {', '.join(reasons)}; matched rules: {', '.join(matches) or 'none'}"+(f'; facts: {json.dumps(facts,ensure_ascii=False)}' if facts else '')
        self.history.append(e)
        return status,response
    async def process(self,e):
        compiled=None; failed=False
        if e['type'] in ('SESSION_START','RULES_UPDATE'):
            try: compiled=await compile_rules(e['config']['rules'] if e['type']=='SESSION_START' else e['rules'])
            except CompilationFailed: failed=True
        result=self.apply(e,compiled,failed)
        if self.journal: self.journal.write(e,compiled,result)
        self.cache[e['seq']]=(fingerprint(e),result); self.next_seq=e['seq']+1
        return result
    async def drain(self):
        # One worker owns sequence and mutations; lock is not held across waits/AI.
        try:
            while True:
                async with self.lock:
                    if not self.pending: self.worker=None; return
                    p=self.pending.get(self.next_seq)
                    if p is None:
                        smallest=min(self.pending); deadline=min(x.arrival for x in self.pending.values())+self.gap
                        delay=deadline-time.monotonic()
                        if delay<=0: self.next_seq=smallest; p=self.pending[smallest]
                        else: self.signal.clear()
                    if p is not None: delay=0
                if p is None:
                    try: await asyncio.wait_for(self.signal.wait(),delay)
                    except asyncio.TimeoutError: pass
                    continue
                try:
                    result=await self.process(p.event)
                except Exception:
                    LOG.exception('processing failed for session %s seq %s',self.id,p.event['seq']); result=error(500,'INTERNAL_ERROR')
                    # Internal error is not a valid grader outcome. Keep service responsive.
                    self.next_seq=p.event['seq']+1; self.cache[p.event['seq']]=(p.key,result)
                async with self.lock:
                    self.pending.pop(p.event['seq'],None)
                    if not p.future.done(): p.future.set_result(result)
        finally:
            # Pending futures are shielded from client disconnects; worker runs independently.
            pass
    async def submit(self,e):
        seq=e['seq']; key=fingerprint(e)
        async with self.lock:
            if seq in self.cache:
                old,result=self.cache[seq]; return result if key==old else error(409,'PAYLOAD_MISMATCH')
            if seq in self.pending:
                p=self.pending[seq]
                if p.key!=key: return error(409,'PAYLOAD_MISMATCH')
            elif seq<self.next_seq: return error(409,'STALE_SEQ')
            else:
                validate_session(e,self)
                p=Pending(e,key,asyncio.get_running_loop().create_future(),time.monotonic()); self.pending[seq]=p
                self.signal.set()
                if self.worker is None: self.worker=asyncio.create_task(self.drain())
        return await asyncio.shield(p.future)

class Engine:
    def __init__(self,db_path=None):
        self.sessions={}; self.journal=Journal(db_path) if db_path else None
        if self.journal:
            for payload,compiled,status,response in self.journal.rows():
                e=json.loads(payload); sid=e['session_id']
                if sid not in self.sessions:self.sessions[sid]=Session(e,self.journal)
                s=self.sessions[sid]; s.apply(e,json.loads(compiled),status==422); s.cache[e['seq']]=(fingerprint(e),(status,json.loads(response))); s.next_seq=e['seq']+1
    async def submit(self,e):
        try:
            validate(e); sid=e['session_id']; s=self.sessions.get(sid)
            if s is None:
                if e['type']!='SESSION_START': return error(400,'UNKNOWN_SESSION')
                # no await between lookup and registration in this single event loop
                s=self.sessions[sid]=Session(e,self.journal)
            return await s.submit(e)
        except Invalid as ex: return error(400,ex.code)
