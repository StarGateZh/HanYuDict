from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from app.auth import is_auth_enabled, verify_session_request
from app.cards_store import HanCardsStore
from app.config import HOST, PORT, PUBLIC_DIR
from app.dict_store import HanYuDictStore
from app.routes import create_api_router

PUBLIC_API_PATHS = {"/api/health", "/api/auth"}


def create_app() -> FastAPI:
    dict_store = HanYuDictStore()
    cards_store = HanCardsStore(dict_store=dict_store)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        threading.Thread(target=cards_store.ensure_schema_and_seed, daemon=True).start()
        yield

    application = FastAPI(title="HanYuDict · 汉语字典深度研习站", lifespan=lifespan)
    application.state.dict_store = dict_store
    application.state.cards_store = cards_store

    @application.middleware("http")
    async def auth_middleware(request: Request, call_next):
        path = request.url.path
        if request.method != "OPTIONS" and path.startswith("/api/") and path not in PUBLIC_API_PATHS:
            if is_auth_enabled() and not verify_session_request(request):
                return JSONResponse(
                    {"error": "请先输入访问密码解锁", "authRequired": True},
                    status_code=401,
                )
        return await call_next(request)

    application.include_router(create_api_router(dict_store, cards_store))
    application.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="static")
    return application


app = create_app()

if __name__ == "__main__":
    uvicorn.run("main:app", host=HOST, port=PORT)
