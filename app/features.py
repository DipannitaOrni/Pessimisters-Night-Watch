"""All named facts and features in Rule Language §2."""
from datetime import datetime, date
from collections import defaultdict
OUT = {'TRANSFER','MFS_CASHOUT','CARD_TXN','BILL_PAY'}
IN = {'SALARY_CREDIT','REMITTANCE_IN'}
MONEY = OUT | IN
A,C,D,K,P = 'account_id','customer.id','device_id','card_id','counterparty.account_id'
EVENT_FIELDS = set('type amount account_id customer.id customer.segment customer.age_band customer.account_age_days customer.last_active_days customer.avg_monthly_out customer.home_geo geo device_id rail memo counterparty.account_id counterparty.bank counterparty.name counterparty.first_seen agent_id card_id merchant.id merchant.category merchant.country entry_mode biller_category source source_country success old_device_id new_device_id method beneficiary.account_id beneficiary.bank beneficiary.name ref_seq verdict'.split())
BUILTINS = set('account.balance txn.hour txn.geo_is_home txn.amount_pct_of_monthly_avg counterparty.is_new counterparty.first_seen_days counterparty.confirmed_fraud counterparty.mins_since_beneficiary_add'.split())
def get(obj,path):
    for p in path.split('.'):
        if not isinstance(obj,dict): return None
        obj=obj.get(p)
    return obj

def dt(s): return datetime.fromisoformat(s)
def eq(a,b): return type(a) is type(b) and a==b
# key, event types, window minutes, aggregation, field, filter, include current
SPECS={}
def add(name,key,types,window,agg='count',field=None,where=None,inc=False):
    SPECS['f.'+name]=(key,set(types.split()) if isinstance(types,str) else types,window,agg,field,where,inc)
add('agents_90m',A,'MFS_CASHOUT',90,'distinct','agent_id',inc=True)
add('bills_20m',A,'BILL_PAY',20)
for n,w in [('card_30m',30),('card_cnt_5m',5),('card_count_10m',10),('card_txn_15m',15)]: add(n,K,'CARD_TXN',w)
add('card_max_120m',K,'CARD_TXN',120,'max','amount',inc=True)
add('card_max_30m',K,'CARD_TXN',30,'max','amount')
add('cash_count_60m',C,'MFS_CASHOUT',60)
add('cash_max_45m',A,'MFS_CASHOUT',45,'max','amount')
add('cashouts_10m',A,'MFS_CASHOUT',10)
add('cp_senders_30m',P,'TRANSFER',30,'distinct',A,inc=True)
add('cust_amt_60m',C,'TRANSFER LOGIN',60,'sum','amount')
add('dev_big_60m',D,'TRANSFER MFS_CASHOUT',60,where=lambda e:type(e.get('amount')) is int and e['amount']>=10000)
fail=lambda e:e.get('success') is False
add('dev_fail_30m',D,'LOGIN',30,where=fail)
add('dev_people_60m',D,'LOGIN TRANSFER',60,'distinct',C)
add('devices_60m',C,'LOGIN',60,'distinct',D)
add('failed_25m',C,'LOGIN',25,where=fail)
for w in (20,30,45,60): add(f'failed_logins_{w}m',C,'LOGIN',w,where=fail)
add('last_memo',A,'TRANSFER',None,'last','memo')
add('last_out_memo',A,'TRANSFER MFS_CASHOUT',None,'last','memo')
add('last_reset_method',C,'PASSWORD_RESET',None,'last','method')
for n,types,key,where in [('device_change','DEVICE_CHANGE',C,None),('fail','LOGIN',C,fail),('login','LOGIN',C,lambda e:e.get('success') is True),('out',OUT,A,None),('reset','PASSWORD_RESET',C,None),('sim_swap','SIM_SWAP',C,None)]: add('mins_since_'+n,key,types,None,'since',where=where)
add('new_device',C,'DEVICE_CHANGE',None,'last','new_device_id')
add('out_cnt_60m',A,OUT,60)
for w in (10,15,20,25,30): add(f'out_count_{w}m',A,OUT,w)
add('out_new_sum_90m',A,'TRANSFER',90,'sum','amount',lambda e:get(e,'counterparty.first_seen') is None)
add('out_sum_30m_inc',A,OUT,30,'sum','amount',inc=True)
for w in (15,30,60,90): add(f'out_sum_{w}m',A,OUT,w,'sum','amount')
for n,w,inc in [('payers_60m',60,False),('senders_15m',15,True),('senders_to_cp_60m',60,True)]: add(n,P,'TRANSFER',w,'distinct',A,inc=inc)
add('small_card_10m',K,'CARD_TXN',10,where=lambda e:type(e.get('amount')) is int and e['amount']<=100)
add('tr_max_60m',A,'TRANSFER',60,'max','amount')

class History:
    def __init__(self): self.events={}; self.index=defaultdict(list)
    def append(self,e):
        self.events[e['seq']]=e
        t=dt(e['ts'])
        for k in (A,C,D,K,P):
            v=get(e,k)
            if v is not None and isinstance(v,(str,int,bool)): self.index[k,type(v),v].append((t,e))
    def rows(self,e,key):
        v=get(e,key)
        return self.index.get((key,type(v),v),[]) if isinstance(v,(str,int,bool)) else []

def feature(name,e,s):
    t=dt(e['ts']); typ=e['type']; cp=e.get('counterparty',{}); customer=e.get('customer',{})
    if name.startswith('event.'):
        path=name[6:]; return get(e,path) if path in EVENT_FIELDS else None
    if name=='account.balance': return s.balances[e[A]] if typ in OUT else None
    if name=='txn.hour': return t.hour if typ in OUT else None
    if name=='txn.geo_is_home': return e['geo']==customer['home_geo'] if typ in OUT and 'geo' in e else None
    if name=='txn.amount_pct_of_monthly_avg': return e['amount']*100//max(1,customer['avg_monthly_out']) if typ in OUT else None
    if name.startswith('counterparty.'):
        if typ!='TRANSFER': return None
        if name=='counterparty.is_new': return cp['first_seen'] is None
        if name=='counterparty.first_seen_days': return (t.date()-date.fromisoformat(cp['first_seen'])).days if cp['first_seen'] is not None else None
        if name=='counterparty.confirmed_fraud': return cp[A] in s.fraud_payees
        if name=='counterparty.mins_since_beneficiary_add':
            for time,row in reversed(s.history.rows(e,C)):
                if row['type']=='BENEFICIARY_ADD' and get(row,'beneficiary.account_id')==cp[A]: return int((t-time).total_seconds()//60)
        return None
    if name not in SPECS: return None
    key,types,window,agg,field,where,inc=SPECS[name]
    if get(e,key) is None: return None
    rows=[]
    for time,row in reversed(s.history.rows(e,key)):
        delta=(t-time).total_seconds()
        if window is not None and delta>window*60: break
        if delta<0 or row['type'] not in types or (where and not where(row)): continue
        if agg=='since': return int(delta//60)
        if agg=='last': return get(row,field)
        rows.append(row)
    if inc and typ in types and (not where or where(e)): rows.append(e)
    if agg in ('since','last'): return None
    if agg=='count': return len(rows)
    values=[get(row,field) for row in rows if get(row,field) is not None]
    if agg=='distinct': return len({(type(v),v) for v in values if isinstance(v,(str,int,bool))})
    values=[v for v in values if type(v) is int]
    if agg=='sum': return sum(values)
    if agg=='max': return max(values,default=None)
    return None
