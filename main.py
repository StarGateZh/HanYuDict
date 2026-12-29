from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from app.auth import is_auth_enabled, verify_session_request
from app.cards_store import HanCardsStore
from app.config import ENABLE_OPENAPI_DOCS, HOST, PORT, PUBLIC_DIR
from app.dict_store import HanYuDictStore
from app.routes import create_api_router

PUBLIC_API_PATHS = {"/api/health", "/api/auth"}

CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "media-src 'self' blob:; "
    "connect-src 'self'; "
    "font-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'self'"
)


def create_app() -> FastAPI:
    dict_store = HanYuDictStore()
    cards_store = HanCardsStore(dict_store=dict_store)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        threading.Thread(target=cards_store.ensure_schema_and_seed, daemon=True).start()
        yield

    application = FastAPI(
        title="HanYuDict · 汉语字典深度研习站",
        lifespan=lifespan,
        docs_url="/docs" if ENABLE_OPENAPI_DOCS else None,
        redoc_url="/redoc" if ENABLE_OPENAPI_DOCS else None,
        openapi_url="/openapi.json" if ENABLE_OPENAPI_DOCS else None,
    )
    application.state.dict_store = dict_store
    application.state.cards_store = cards_store

    @application.middleware("http")
    async def security_and_auth_middleware(request: Request, call_next):
        path = request.url.path
        if request.method != "OPTIONS" and path.startswith("/api/") and path not in PUBLIC_API_PATHS:
            if is_auth_enabled() and not verify_session_request(request):
                return JSONResponse(
                    {"error": "请先输入访问密码解锁", "authRequired": True},
                    status_code=401,
                )

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Content-Security-Policy", CSP_POLICY)
        is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        if is_https:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    application.include_router(create_api_router(dict_store, cards_store))
    if PUBLIC_DIR.is_dir():
        application.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="static")
    return application


app = create_app()
application = app

if __name__ == "__main__":
    uvicorn.run("main:app", host=HOST, port=PORT)
