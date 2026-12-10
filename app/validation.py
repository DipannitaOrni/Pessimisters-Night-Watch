import re
from datetime import datetime,date
from .features import MONEY
class Invalid(Exception):
    def __init__(self,code): self.code=code

def invalid(code='INVALID_FIELD'): raise Invalid(code)
def require(o,k,typ,nullable=False):
    if k not in o or (o[k] is None and not nullable): invalid('MISSING_FIELD')
    v=o[k]
    if v is None and nullable: return v
    if type(v) is not typ: invalid()
    return v

def enum(o,k,values):
    v=require(o,k,str)
    if v not in values: invalid()
    return v

def integer(o,k,minimum=0):
    v=require(o,k,int)
    if v<minimum: invalid()
    return v

def timestamp(o,k):
    v=require(o,k,str)
    if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+06:00',v): invalid()
    try: return datetime.fromisoformat(v)
    except ValueError: invalid()

FIELDS={'ANALYST_VERDICT':('ref_seq','verdict'),'BENEFICIARY_ADD':('beneficiary',),'BILL_PAY':('biller_category',),'CARD_TXN':('card_id','merchant','entry_mode'),'DEVICE_CHANGE':('old_device_id','new_device_id'),'LOGIN':('device_id','geo','success'),'MFS_CASHOUT':('agent_id','geo'),'PASSWORD_RESET':('device_id','method'),'REMITTANCE_IN':('source_country',),'RULES_UPDATE':('rules',),'SALARY_CREDIT':('source',),'SESSION_END':(),'SESSION_START':('config',),'SIM_SWAP':(),'TRANSFER':('rail','device_id','geo','counterparty')}
NO_CUSTOMER={'ANALYST_VERDICT','RULES_UPDATE','SESSION_START','SESSION_END'}
BLOCKS={'beneficiary':('account_id','bank','name'),'merchant':('id','category','country'),'counterparty':('account_id','bank','name')}
ENUMS={'rail':{'NPSB','BEFTN','RTGS','INTERNAL'},'entry_mode':{'ONLINE','POS'},'verdict':{'FRAUD','LEGIT'}}

def validate(e):
    if not isinstance(e,dict): invalid('MALFORMED_JSON')
    require(e,'session_id',str); integer(e,'seq',1); typ=require(e,'type',str)
    if typ not in FIELDS: invalid('UNKNOWN_TYPE')
    t=timestamp(e,'ts'); r=timestamp(e,'received_at')
    if r<t: invalid()
    if (e['seq']==1)!=(typ=='SESSION_START'): invalid()
    if typ not in NO_CUSTOMER:
        c=require(e,'customer',dict)
        for k in ('id','home_geo'): require(c,k,str)
        enum(c,'segment',{'STUDENT','SALARIED','BUSINESS','ELDERLY','EXPAT_FAMILY','GENERAL'})
        enum(c,'age_band',{'18-25','26-35','36-45','46-59','60+'})
        for k in ('account_age_days','last_active_days','avg_monthly_out'): integer(c,k)
    if typ in MONEY: require(e,'account_id',str); integer(e,'amount',1)
    for k in FIELDS[typ]:
        if k in ENUMS: enum(e,k,ENUMS[k])
        elif k in BLOCKS:
            block=require(e,k,dict)
            for f in BLOCKS[k]: require(block,f,str)
            if k=='counterparty':
                d=require(block,'first_seen',str,True)
                if d is not None:
                    try:
                        if not re.fullmatch(r'\d{4}-\d\d-\d\d',d): invalid()
                        date.fromisoformat(d)
                    except ValueError: invalid()
        elif k=='success': require(e,k,bool)
        elif k=='ref_seq': integer(e,k,1) # future references explicitly have no effect
        elif k=='rules': require(e,k,dict)
        elif k=='config':
            c=require(e,k,dict)
            if timestamp(c,'night_start')>timestamp(c,'night_end'): invalid()
            integer(c,'hold_capacity_per_hour'); integer(c,'gap_timeout_ms',1)
            accounts=require(c,'accounts',list); seen=set()
            for a in accounts:
                if not isinstance(a,dict): invalid()
                aid=require(a,'account_id',str); require(a,'customer_id',str); integer(a,'balance')
                if aid in seen: invalid()
                seen.add(aid)
            require(c,'rules',dict)
        else: require(e,k,str)
    if typ in {'TRANSFER','MFS_CASHOUT'} and e.get('memo') is not None: require(e,'memo',str)

def validate_session(e,s):
    if e['type'] in MONEY:
        if e['account_id'] not in s.balances: invalid('UNKNOWN_ACCOUNT')
        if e['type']=='TRANSFER' and e['rail']=='INTERNAL' and e['counterparty']['account_id'] not in s.balances: invalid('UNKNOWN_ACCOUNT')
