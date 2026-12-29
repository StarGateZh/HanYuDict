from __future__ import annotations

import json
import threading
from typing import Any

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse

from app.auth import (
    clear_failed_attempts,
    clear_session_cookie,
    client_ip_from_request,
    is_auth_enabled,
    is_rate_limited,
    record_failed_attempt,
    set_session_cookie,
    verify_password,
    verify_session_request,
)
from app.cards_store import HanCardsStore
from app.dict_store import HanYuDictStore
from app.guided_learning import get_guided_bundle
from app.tts import synthesize_tts


def _escape_md_cell(val: str) -> str:
    return val.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _cards_to_markdown(cards: list[dict[str, Any]]) -> str:
    lines = [
        "# HanYuDict 汉语研习微卡片导出表",
        "",
        f"共 {len(cards)} 张研习卡片（本义/出处 → 今义 → 记忆提示）。",
        "",
        "| 字词 / 成语 | 读音 / 反切 | 造字本义 / 出处 | 现代义 / 辨析 | 记忆提示 | 标签 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for c in cards:
        lines.append(
            f"| {_escape_md_cell(str(c.get('term', '')))} "
            f"| {_escape_md_cell(str(c.get('reading', '')))} "
            f"| {_escape_md_cell(str(c.get('origin_meaning', '')))} "
            f"| {_escape_md_cell(str(c.get('modern_meaning', '')))} "
            f"| {_escape_md_cell(str(c.get('mnemonic', '')))} "
            f"| {_escape_md_cell(str(c.get('tags', '')))} |"
        )
    lines.append("")
    return "\n".join(lines)


def create_api_router(dict_store: HanYuDictStore, cards_store: HanCardsStore) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/health")
    def health() -> dict[str, Any]:
        stats = dict_store.get_stats()
        return {
            "ok": stats["ready"],
            "dictEngine": "sqlite-fts5",
            "cardsBackend": cards_store.backend_name,
            "cardsInitError": cards_store.init_error,
            "authRequired": is_auth_enabled(),
            "ttsEngine": "edge-tts",
            **stats,
        }

    @router.get("/auth")
    def auth_status(request: Request) -> dict[str, Any]:
        auth_req = is_auth_enabled()
        return {
            "authRequired": auth_req,
            "authenticated": verify_session_request(request) if auth_req else True,
        }

    @router.post("/auth")
    async def auth_action(request: Request) -> Response:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "无效的 JSON 请求体"}, status_code=400)

        if isinstance(body, dict) and body.get("action") == "logout":
            res = JSONResponse({"ok": True, "authenticated": False})
            clear_session_cookie(res, request)
            return res

        if not is_auth_enabled():
            return JSONResponse({"ok": True, "authRequired": False, "authenticated": True})

        ip = client_ip_from_request(request)
        if is_rate_limited(ip):
            return JSONResponse(
                {"error": "密码错误次数过多，请 1 分钟后再试", "authenticated": False},
                status_code=429,
            )

        password = str(body.get("password") or "") if isinstance(body, dict) else ""
        if not verify_password(password):
            record_failed_attempt(ip)
            return JSONResponse({"error": "访问密码错误", "authenticated": False}, status_code=401)

        clear_failed_attempts(ip)
        res = JSONResponse({"ok": True, "authRequired": True, "authenticated": True})
        set_session_cookie(res, request)
        return res

    @router.get("/zh/guided")
    def guided_learning(level: str = "lv2") -> dict[str, Any]:
        return get_guided_bundle(level)

    @router.get("/zh/search")
    def search_zh(
        q: str = "",
        category: str = "",
        mode: str = "dict",
        limit: int = Query(default=30, ge=1, le=60),
    ) -> dict[str, Any]:
        data = dict_store.search(q, category=category, mode=mode, limit=limit)
        resolved_term = str(data.get("query") or q)
        if resolved_term.strip():
            try:
                data["existingCard"] = cards_store.find_card_by_term(resolved_term)
            except Exception:
                data["existingCard"] = None
        else:
            data["existingCard"] = None
        return data

    @router.get("/zh/suggest")
    def suggest_zh(q: str = "", limit: int = Query(default=10, ge=1, le=20)) -> dict[str, Any]:
        return {"query": q, "suggestions": dict_store.suggest(q, limit)}

    @router.get("/zh/stroke")
    def stroke_zh(seq: str = "", limit: int = Query(default=48, ge=1, le=80)) -> dict[str, Any]:
        return dict_store.lookup_stroke(seq, limit=limit)

    @router.get("/cards")
    def list_cards(due: str = "", status: str = "", tag: str = "", q: str = "") -> dict[str, Any]:
        effective_status = status or ("due" if due == "1" else "all")
        return cards_store.list_cards(status=effective_status, tag=tag, q=q)

    @router.post("/cards", status_code=201)
    async def create_card(request: Request) -> Response:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "无效的 JSON 请求体"}, status_code=400)

        term = str(body.get("term") or "").strip()
        origin_meaning = str(body.get("origin_meaning") or "").strip()
        modern_meaning = str(body.get("modern_meaning") or "").strip()

        if not term:
            return JSONResponse({"error": "字词不能为空"}, status_code=400)
        if not origin_meaning and not modern_meaning:
            return JSONResponse({"error": "请至少填写「本义/出处」或「现代义」"}, status_code=400)

        card = cards_store.create_card({
            "term": term,
            "reading": str(body.get("reading") or "").strip(),
            "origin_meaning": origin_meaning,
            "modern_meaning": modern_meaning,
            "mnemonic": str(body.get("mnemonic") or "").strip(),
            "example": str(body.get("example") or "").strip(),
            "tags": str(body.get("tags") or "").strip(),
        })
        return JSONResponse({"card": card}, status_code=201)

    @router.post("/cards/batch")
    async def batch_cards(request: Request) -> Response:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "无效的 JSON 请求体"}, status_code=400)

        if not isinstance(body, dict) or not isinstance(body.get("cards"), list):
            return JSONResponse({"error": "缺少 cards 列表"}, status_code=400)

        duplicate_mode = "merge" if body.get("duplicateMode") == "merge" else "skip"
        res = cards_store.batch_upsert_cards(body["cards"], duplicate_mode=duplicate_mode)
        return JSONResponse({"ok": True, "duplicateMode": duplicate_mode, **res})

    @router.post("/cards/bulk")
    async def bulk_cards_action(request: Request) -> Response:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "无效的 JSON 请求体"}, status_code=400)

        if not isinstance(body, dict) or not isinstance(body.get("ids"), list):
            return JSONResponse({"error": "缺少卡片 ids"}, status_code=400)

        action = str(body.get("action") or "").strip()
        tag = str(body.get("tag") or "").strip()
        try:
            ids = [int(x) for x in body["ids"]]
            res = cards_store.bulk_update_cards(ids, action=action, tag=tag)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

        return JSONResponse({"ok": True, "action": action, **res})

    @router.put("/cards/{card_id}")
    async def update_card(card_id: int, request: Request) -> Response:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "无效的 JSON 请求体"}, status_code=400)

        try:
            updated = cards_store.update_card(card_id, body if isinstance(body, dict) else {})
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

        if updated is None:
            return JSONResponse({"error": "研习卡片不存在"}, status_code=404)
        return JSONResponse({"card": updated})

    @router.delete("/cards/{card_id}")
    def delete_card(card_id: int) -> Response:
        if not cards_store.delete_card(card_id):
            return JSONResponse({"error": "研习卡片不存在"}, status_code=404)
        return JSONResponse({"ok": True, "deletedId": card_id})

    @router.post("/cards/{card_id}/review")
    async def review_card(card_id: int, request: Request) -> Response:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "无效的 JSON 请求体"}, status_code=400)

        rating = body.get("rating") if isinstance(body, dict) else None
        if rating not in ("again", "hard", "good"):
            return JSONResponse({"error": "rating 必须是 again / hard / good 之一"}, status_code=400)

        res = cards_store.review_card(card_id, rating)
        if res is None:
            return JSONResponse({"error": "研习卡片不存在"}, status_code=404)
        return JSONResponse(res)

    @router.get("/export")
    def export_cards(format: str = "json") -> Response:
        cards = cards_store.export_cards()
        if format == "md":
            return Response(
                content=_cards_to_markdown(cards),
                media_type="text/markdown; charset=utf-8",
                headers={
                    "Content-Disposition": 'attachment; filename="hanyudict-cards.md"',
                    "Cache-Control": "no-store",
                },
            )

        payload = {"version": 1, "count": len(cards), "cards": cards}
        return Response(
            content=json.dumps(payload, ensure_ascii=False, indent=2),
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="hanyudict-cards-backup.json"',
                "Cache-Control": "no-store",
            },
        )

    @router.post("/import")
    async def import_cards(request: Request) -> Response:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "无效的 JSON 备份格式"}, status_code=400)

        if isinstance(body, list):
            cards = body
            mode = "merge"
        elif isinstance(body, dict) and isinstance(body.get("cards"), list):
            cards = body["cards"]
            mode = "replace" if body.get("mode") == "replace" else "merge"
        else:
            return JSONResponse({"error": "备份 JSON 缺少 cards 数组"}, status_code=400)

        res = cards_store.import_cards(cards, mode=mode)
        return JSONResponse({"ok": True, "mode": mode, **res})

    @router.get("/tts")
    async def tts_proxy(text: str = "", voice: str = "female") -> Response:
        clean = text.strip()
        if not clean or len(clean) > 80:
            return JSONResponse({"error": "text 参数无效"}, status_code=400)
        if voice not in ("female", "male", "zh"):
            voice = "female"

        audio = await synthesize_tts(clean, voice)
        if not audio:
            return JSONResponse({"error": "TTS 服务暂时不可用，请使用浏览器兜底发音"}, status_code=503)

        return Response(
            content=audio,
            media_type="audio/mpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    return router
