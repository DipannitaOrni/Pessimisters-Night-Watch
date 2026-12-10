import json, os
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from .engine import Engine

def create_app(db_path=None):
    app=FastAPI(title='Night Watch',docs_url=None,redoc_url=None,openapi_url=None)
    engine=Engine(db_path); app.state.engine=engine
    @app.get('/health')
    async def health(): return {'status':'ok'}
    @app.post('/decide')
    async def decide(request:Request):
        try:
            data=json.loads(await request.body(),parse_constant=lambda v: (_ for _ in ()).throw(ValueError(v)))
        except (ValueError,UnicodeError,RecursionError): return JSONResponse({'error':'MALFORMED_JSON'},status_code=400)
        status,result=await engine.submit(data); return JSONResponse(result,status_code=status)
    return app
app=create_app(os.getenv('NIGHTWATCH_DB') or None)
