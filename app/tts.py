from __future__ import annotations

import asyncio
from collections import OrderedDict
import edge_tts

VOICE_MAP = {
    "female": "zh-CN-XiaoxiaoNeural",
    "male": "zh-CN-YunxiNeural",
    "zh": "zh-CN-XiaoxiaoNeural",
}

_MAX_CACHE_ITEMS = 160
_tts_cache: OrderedDict[tuple[str, str], bytes] = OrderedDict()


async def synthesize_tts(text: str, voice_mode: str = "female") -> bytes | None:
    """Generate natural Mandarin MP3 audio via edge-tts with LRU cache."""
    clean = text.strip()
    if not clean or len(clean) > 80:
        return None

    voice = VOICE_MAP.get(voice_mode, VOICE_MAP["female"])
    cache_key = (voice, clean)
    if cache_key in _tts_cache:
        _tts_cache.move_to_end(cache_key)
        return _tts_cache[cache_key]

    try:
        async def _generate() -> bytes:
            communicate = edge_tts.Communicate(clean, voice)
            chunks: list[bytes] = []
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    chunks.append(chunk["data"])
            return b"".join(chunks)

        audio = await asyncio.wait_for(_generate(), timeout=5.5)
        if not audio:
            return None

        _tts_cache[cache_key] = audio
        _tts_cache.move_to_end(cache_key)
        while len(_tts_cache) > _MAX_CACHE_ITEMS:
            _tts_cache.popitem(last=False)
        return audio
    except Exception:
        return None
