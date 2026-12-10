"""Live HTTP replay with real out-of-order arrival. Requires httpx."""
import asyncio,json,sys,uuid
from pathlib import Path
import httpx
async def main(base):
    data=json.loads((Path(__file__).parents[1]/'fixtures/Night_Watch_Night_0.json').read_text()); ds=data['deliveries']; sid='replay-'+uuid.uuid4().hex[:12]; results={}
    async with httpx.AsyncClient(base_url=base,timeout=8) as c:
        h=await c.get('/health'); h.raise_for_status(); assert h.json()=={'status':'ok'}
        async def send(d):
            e={**d['event'],'session_id':sid}; r=await c.post('/decide',json=e); results[e['seq']]=(r.status_code,r.json())
        await send(ds[0]); await send(ds[1]); future=asyncio.create_task(send(ds[3])); await asyncio.sleep(.05); await send(ds[2]); await future
        for d in ds[4:]: await send(d)
        passed=0
        for d in ds:
            seq=d['event']['seq']; status,body=results[seq]; exp=d['body']; actual={k:v for k,v in body.items() if k!='explanation'}; expected={k:v for k,v in exp.items() if k!='explanation'}
            ok=status==d['status'] and actual==expected and ('explanation' not in exp or isinstance(body.get('explanation'),str))
            passed+=ok; print(f'Seq {seq}: '+('PASS' if ok else f'FAIL {status} {body}'))
        print(f'{passed}/{len(ds)} deliveries passed'); return 0 if passed==len(ds) else 1
if __name__=='__main__': raise SystemExit(asyncio.run(main(sys.argv[1] if len(sys.argv)>1 else 'http://localhost:8000')))
