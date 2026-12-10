import asyncio, copy, json, os, tempfile
from pathlib import Path
import httpx
import pytest
from app.ai import compiler
from app.main import create_app
from app.engine import Engine
from app.ai.rule_engine import evaluate_condition as evaluate
from app.features import feature,SPECS,BUILTINS

FIXTURE=json.loads((Path(__file__).parents[1]/'fixtures/Night_Watch_Night_0.json').read_text())
EVENTS=[d['event'] for d in FIXTURE['deliveries']]
C=EVENTS[1]['customer']

@pytest.fixture(autouse=True)
def offline_compiler_transport(monkeypatch):
    # Fixture-only translations: tests exercise the real compiler, validator,
    # evaluator and API without any external API or production fallback.
    compiler._cache.clear()
    L = lambda fact, op, value: {'fact':fact,'op':op,'value':value}
    def body(when,decision,reason,freeze=False,stop=False):
        return {'when':when,'then':{'decision':decision,'reason':reason,'freeze':freeze},'stop':stop}
    ato = body({'all':[L('f.mins_since_sim_swap','lte',60),L('counterparty.is_new','eq',True),{'any':[L('event.amount','gte',50000),L('f.out_count_10m','gte',1)]}]},'DECLINE','ACCOUNT_TAKEOVER',True,True)
    login = body({'all':[L('f.failed_logins_45m','gte',2),L('f.mins_since_sim_swap','lte',60)]},'HOLD','ACCOUNT_TAKEOVER')
    first = EVENTS[0]['config']['rules']['rules'][0]['text']
    updated = next(e for e in EVENTS if e['type']=='RULES_UPDATE')['rules']['rules']
    translations = {first:ato,updated[0]['text']:ato,updated[1]['text']:login}
    translations["If the amount is at least 100 Taka, then decline it as an account takeover and freeze the account, and don't check any further rules."] = body(L('event.amount','gte',100),'DECLINE','ACCOUNT_TAKEOVER',True,True)
    translations['If the amount is at least 100 Taka, then hold it as an account takeover, and keep checking the rest.'] = body(L('event.amount','gte',100),'HOLD','ACCOUNT_TAKEOVER')
    async def fake(system,user):
        for text,compiled in translations.items():
            if text in user:return json.dumps(compiled)
        raise RuntimeError('Unmapped test rule')
    monkeypatch.setattr(compiler,'default_llm',fake)
    yield
    compiler._cache.clear()

def run(coro): return asyncio.run(coro)
def event(seq,typ='TRANSFER',sid='test',**kwargs):
    e={'session_id':sid,'seq':seq,'type':typ,'ts':f'2026-12-10T23:{seq//60:02}:{seq%60:02}+06:00','received_at':f'2026-12-10T23:{seq//60:02}:{seq%60:02}+06:00'}
    if typ in ['TRANSFER','SALARY_CREDIT','REMITTANCE_IN','CARD_TXN','MFS_CASHOUT','BILL_PAY','LOGIN','SIM_SWAP','BENEFICIARY_ADD','PASSWORD_RESET','DEVICE_CHANGE']: e['customer']=copy.deepcopy(C)
    if typ=='TRANSFER': e.update(account_id='A-113',amount=100,rail='NPSB',device_id='D-1',geo='Dhaka',counterparty={'account_id':'X-1','bank':'Other','name':'Payee','first_seen':None})
    e.update(kwargs); return e

def start(sid='test',balance=1000,capacity=1,default='APPROVE',rules=None,gap=40):
    c=copy.deepcopy(EVENTS[0]['config']); c.update(hold_capacity_per_hour=capacity,gap_timeout_ms=gap,accounts=[{'account_id':'A-113','customer_id':'C-113','balance':balance},{'account_id':'A-2','customer_id':'C-2','balance':50}],rules={'version':'v','default':{'decision':default,'reason':'NONE'},'rules':rules or []})
    return event(1,'SESSION_START',sid,config=c)

def test_night_zero(monkeypatch):
    async def scenario():
        app=create_app(); results={}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
            assert (await client.get('/health')).json()=={'status':'ok'}
            async def send(d):
                resp=await client.post('/decide',json=d['event']); results[d['event']['seq']]=(resp.status_code,resp.json())
            ds=FIXTURE['deliveries']; await send(ds[0]); await send(ds[1]); t=asyncio.create_task(send(ds[3])); await asyncio.sleep(.025); await send(ds[2]); await t
            for d in ds[4:]:await send(d)
            for d in ds:
                status,body=results[d['event']['seq']]; assert status==d['status']
                expected=d['body']; assert {k:v for k,v in body.items() if k!='explanation'}=={k:v for k,v in expected.items() if k!='explanation'}
                if 'explanation' in expected: assert isinstance(body['explanation'],str) and body['explanation']
            assert results[6][1]['balance_after']==65000
            assert (await client.post('/decide',json=ds[5]['event'])).json()==results[6][1]
    run(scenario())

def test_concurrent_and_isolated():
    async def scenario():
        en=Engine(); await en.submit(start(balance=1000)); await en.submit(start('other',balance=500))
        results=await asyncio.gather(*(en.submit(event(i)) for i in reversed(range(2,32))))
        assert sum(x[1]['decision']=='APPROVE' for x in results)==10
        assert en.sessions['test'].balances['A-113']==0
        assert (await en.submit(event(2,sid='other')))[1]['balance_after']==400
    run(scenario())

def test_gap_duplicate_mismatch_validation():
    async def scenario():
        en=Engine(); await en.submit(start()); invalid=event(2,amount=0)
        assert await en.submit(invalid)==(400,{'error':'INVALID_FIELD'})
        e=event(3); a,b=await asyncio.gather(en.submit(e),en.submit(copy.deepcopy(e))); assert a==b
        assert await en.submit(event(2))==(409,{'error':'STALE_SEQ'})
        assert await en.submit(event(3,amount=200))==(409,{'error':'PAYLOAD_MISMATCH'})
        assert await en.submit(event(4,account_id='missing'))==(400,{'error':'UNKNOWN_ACCOUNT'})
        assert (await en.submit(event(4)))[1]['balance_after']==800
        assert await en.submit(event(2,sid='missing'))==(400,{'error':'UNKNOWN_SESSION'})
    run(scenario())

def test_hold_verdict_internal_and_capacity():
    async def scenario():
        en=Engine(); await en.submit(start(default='HOLD'))
        cp={'account_id':'A-2','bank':'Byte','name':'Payee','first_seen':None}
        r=await en.submit(event(2,rail='INTERNAL',counterparty=cp)); assert r[1]['decision']=='HOLD'; assert en.sessions['test'].balances['A-2']==50
        await en.submit(event(3,'ANALYST_VERDICT',ref_seq=2,verdict='LEGIT')); assert en.sessions['test'].balances['A-2']==150
        await en.submit(event(4,'ANALYST_VERDICT',ref_seq=2,verdict='LEGIT')); assert en.sessions['test'].balances['A-2']==150
        r=await en.submit(event(5)); assert r[1]['reason_codes']==['HOLD_CAPACITY_EXCEEDED']; assert r[1]['balance_after']==800
        await en.submit(start('second',default='HOLD'))
        await en.submit(event(2,sid='second')); await en.submit(event(3,'ANALYST_VERDICT',sid='second',ref_seq=2,verdict='FRAUD')); assert en.sessions['second'].balances['A-113']==1000
        assert 'X-1' in en.sessions['second'].fraud_payees
    run(scenario())

def test_freeze_credit_and_history(monkeypatch):
    async def scenario():
        en=Engine(); rule={'id':'freeze','priority':1,'enabled':True,'text':'If the amount is at least 100 Taka, then decline it as an account takeover and freeze the account, and don\'t check any further rules.'}
        await en.submit(start(rules=[rule])); r=await en.submit(event(2)); assert r[1]['actions']==[{'type':'FREEZE','account_id':'A-113'}]
        r=await en.submit(event(3)); assert r[1]['reason_codes']==['ACCOUNT_FROZEN']
        r=await en.submit(event(4,'SALARY_CREDIT',account_id='A-113',amount=20,source='Employer')); assert r[1]['balance_after']==1020
        s=en.sessions['test']; assert feature('f.out_count_10m',event(5),s)==2
    run(scenario())

def test_compilation_failure_and_recovery(monkeypatch):
    async def scenario():
        with tempfile.TemporaryDirectory() as td:
            db = str(Path(td) / 'journal.sqlite3')
            en = Engine(db)

            try:
                bad = {
                    'id': 'bad',
                    'priority': 1,
                    'enabled': True,
                    'text': 'not a rule'
                }

                s = start(rules=[bad], default='HOLD')
                assert (await en.submit(s))[0] == 422

                r = await en.submit(event(2))
                assert r[1]['decision'] == 'HOLD'

            finally:
                en.journal.db.close()

            en2 = Engine(db)

            try:
                assert await en2.submit(event(2)) == r

                await en2.submit(
                    event(
                        3,
                        'ANALYST_VERDICT',
                        ref_seq=2,
                        verdict='FRAUD'
                    )
                )

                assert en2.sessions['test'].balances['A-113'] == 1000

                assert await en2.submit(s) == (
                    422,
                    {'error': 'COMPILATION_FAILED'}
                )

            finally:
                en2.journal.db.close()

    run(scenario())

def test_operators():
    def f(op,v,a):return evaluate({'fact':'event.amount','op':op,'value':v},{'event.amount':a})
    assert not f('eq',1,True) and not f('neq',1,True)
    assert not f('neq',1,None) and not f('not_in',[],None)
    assert f('is_missing',None,None) and f('contains_any',['É'],'e\u0301')
    assert f('not_in',[True],1) and not f('in',[True],1)
    assert evaluate({'all':[]},{}) and not evaluate({'any':[]},{})
    assert evaluate({'not':{'fact':'event.amount','op':'eq','value':1}},{})
    assert f('gt',2**40,2**41)

def test_all_feature_keys_on_empty_history():
    async def scenario():
        en=Engine(); await en.submit(start()); s=en.sessions['test']
        for key in SPECS.keys()|BUILTINS: feature(key,event(2),s)
        assert feature('counterparty.is_new',event(2),s) is True
        assert feature('f.out_count_10m',event(2),s)==0
        assert feature('f.card_count_10m',event(2),s) is None
        assert feature('f.senders_15m',event(2),s)==1
        assert feature('f.out_sum_30m_inc',event(2),s)==100
        assert feature('f.out_sum_30m',event(2),s)==0
    run(scenario())

def test_update_failure_keeps_previous_rules(monkeypatch):
    async def scenario():
        en=Engine(); good={'id':'hold','priority':1,'enabled':True,'text':'If the amount is at least 100 Taka, then hold it as an account takeover, and keep checking the rest.'}
        await en.submit(start(rules=[good],capacity=10))
        update=event(2,'RULES_UPDATE',rules={'version':'bad','default':{'decision':'DECLINE','reason':'NONE'},'rules':[dict(good,text='broken')]})
        assert await en.submit(update)==(422,{'error':'COMPILATION_FAILED'})
        assert await en.submit(update)==(422,{'error':'COMPILATION_FAILED'})
        assert (await en.submit(event(3)))[1]['matched_rules']==['hold']
    run(scenario())

def test_real_gap_duration():
    async def scenario():
        en=Engine(); await en.submit(start(gap=1500)); loop=asyncio.get_running_loop(); t=loop.time()
        r=await en.submit(event(3)); elapsed=loop.time()-t
        assert 1.45<=elapsed<3 and r[0]==200
        assert await en.submit(event(2))==(409,{'error':'STALE_SEQ'})
    run(scenario())

def test_window_boundaries_and_history():
    async def scenario():
        en=Engine(); await en.submit(start()); s=en.sessions['test']
        a=event(2); a['ts']=a['received_at']='2026-12-10T23:00:00+06:00'; await en.submit(a)
        e=event(3); e['ts']=e['received_at']='2026-12-10T23:10:00+06:00'
        assert feature('f.out_count_10m',e,s)==1
        assert feature('f.out_sum_30m_inc',e,s)==200
        e['ts']=e['received_at']='2026-12-10T23:10:01+06:00'; assert feature('f.out_count_10m',e,s)==0
        assert feature('f.mins_since_out',e,s)==10
        assert feature('f.out_count_99m',e,s) is None
    run(scenario())

def test_http_validation_errors():
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()),base_url='http://test') as c:
            for invalid in (b'{bad',b'[]',b'null',b'{"x": NaN}'):
                r=await c.post('/decide',content=invalid); assert r.status_code==400 and r.json()=={'error':'MALFORMED_JSON'}
            for key,value,expected in [('seq',True,'INVALID_FIELD'),('type','NOT_REAL','UNKNOWN_TYPE'),('session_id',None,'MISSING_FIELD'),('ts','bad','INVALID_FIELD')]:
                e=start(); e[key]=value; r=await c.post('/decide',json=e); assert r.status_code==400 and r.json()=={'error':expected}
            assert (await c.post('/decide',json=start())).status_code==200
            e=event(2); del e['counterparty']['first_seen']; r=await c.post('/decide',json=e); assert r.json()=={'error':'MISSING_FIELD'}
            e=event(2); e['amount']=True; r=await c.post('/decide',json=e); assert r.json()=={'error':'INVALID_FIELD'}
            assert (await c.post('/decide',json=event(2))).status_code==200
    run(scenario())


def test_duplicate_received_at_and_journal():
    async def scenario():
        with tempfile.TemporaryDirectory() as td:
            db=str(Path(td)/'journal.sqlite3'); en=Engine(db)
            assert (await en.submit(start()))[0]==200
            e=event(3); dup=dict(e,received_at='2026-12-10T23:02:00+06:00')
            a,b=await asyncio.gather(en.submit(e),en.submit(dup))
            assert a==b and a[1]['balance_after']==900
            assert await en.submit(dup)==a
            assert await en.submit(dict(dup,amount=200))==(409,{'error':'PAYLOAD_MISMATCH'})
            payload=json.loads(en.journal.db.execute('SELECT payload FROM events WHERE seq=3').fetchone()[0])
            assert payload['received_at']==e['received_at']
            en.journal.db.close()
            recovered=Engine(db)
            assert await recovered.submit(dup)==a
            assert recovered.sessions['test'].balances['A-113']==900
            recovered.journal.db.close()
    run(scenario())
