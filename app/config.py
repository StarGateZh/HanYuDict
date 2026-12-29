from __future__ import annotations

import hashlib
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
PUBLIC_DIR = BASE_DIR / "public"
T2S_MAP_PATH = Path(__file__).resolve().parent / "t2s_map.json"

PORT = int(os.environ.get("PORT") or "3000")
HOST = os.environ.get("HOST") or "0.0.0.0"

DATABASE_URL = (os.environ.get("DATABASE_URL") or "").strip()
HANYU_DB_PATH = Path(os.environ.get("HANYU_DB_PATH") or str(DATA_DIR / "hanyu_dict.db"))
LOCAL_CARDS_DB_PATH = Path(os.environ.get("LOCAL_CARDS_DB_PATH") or str(DATA_DIR / "hanyu_cards.db"))

APP_PASSWORD = (os.environ.get("APP_PASSWORD") or "").strip()
_RAW_SESSION_SECRET = (os.environ.get("SESSION_SECRET") or "").strip()
if _RAW_SESSION_SECRET and _RAW_SESSION_SECRET != "hanyudict-deployvera-session-v1":
    SESSION_SECRET = _RAW_SESSION_SECRET
elif APP_PASSWORD:
    SESSION_SECRET = hashlib.sha256(f"hanyudict::k2::{APP_PASSWORD}".encode("utf-8")).hexdigest()
else:
    SESSION_SECRET = "hanyudict-public-readonly-mode"

ENABLE_OPENAPI_DOCS = os.environ.get("ENABLE_OPENAPI_DOCS", "").strip().lower() in ("1", "true", "yes")

CATEGORY_LABELS = {
    "base": "字词基础",
    "etymology": "字源古文字",
    "idiom": "成语典故",
    "history": "文史百科",
}

ZH_DICT_ORDER = [
    "现代汉语词典",
    "现代汉语词典V3",
    "超级新华字典",
    "国际标准汉字大字典",
    "汉字五笔画检字",
    "汉语辞海",
    "高级汉语大词典",
    "汉语大词典",
    "汉字基因字典",
    "古汉语常用字字典",
    "说文解字",
    "康熙字典",
    "高级汉语成语词典",
    "中华成语词典",
    "小成语词典",
    "汉语近反义词典",
    "汉语反义词典",
    "中华歇后语词典",
    "中国诗词典故词典",
    "中国文化史词典",
    "文史名人名著词典",
    "中国古代历史词典",
    "中国近代史词典",
    "中国历代职官词典",
    "中国地名由来词典",
    "中国名胜词典",
    "教育大辞典",
    "本草纲目",
]
