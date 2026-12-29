from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

from app.config import CATEGORY_LABELS, HANYU_DB_PATH, T2S_MAP_PATH, ZH_DICT_ORDER

NON_WORD_RE = re.compile(r"[^\w\u4e00-\u9fff]+")
HTML_STRIP_RE = re.compile(r"<[^>]+>")
STROKE_SEQ_RE = re.compile(r"^[1-5]{1,30}$")


def seg_cjk_query(text: str) -> str:
    clean = NON_WORD_RE.sub(" ", text).strip()
    tokens: list[str] = []
    for part in clean.split():
        if any("\u4e00" <= ch <= "\u9fff" for ch in part):
            chars = list(part)
            if len(chars) == 1:
                tokens.append(chars[0])
            else:
                for i in range(len(chars) - 1):
                    tokens.append(chars[i] + chars[i + 1])
        else:
            tokens.append(part)
    return " ".join(f'"{t}"' for t in tokens if t)


class HanYuDictStore:
    """Read-only SQLite (B-Tree + T2S + FTS5 + Stroke) query engine for 28 Chinese dictionaries."""

    def __init__(self, db_path: Path = HANYU_DB_PATH, t2s_path: Path = T2S_MAP_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._t2s_trans = self._load_t2s(t2s_path)

    @staticmethod
    def _load_t2s(t2s_path: Path) -> dict[int, str]:
        if not t2s_path.exists():
            return {}
        mapping = json.loads(t2s_path.read_text(encoding="utf-8"))
        return str.maketrans(mapping)

    def to_simp(self, text: str) -> str:
        return text.lower().translate(self._t2s_trans)

    def is_ready(self) -> bool:
        return self.db_path.exists() and self.db_path.stat().st_size > 0

    def _connect_ro(self) -> sqlite3.Connection:
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def get_stats(self) -> dict[str, Any]:
        if not self.is_ready():
            return {"ready": False, "entryCount": 0, "charMetaCount": 0, "strokeCount": 0, "dbSizeMB": 0.0}
        with self._lock:
            conn = self._connect_ro()
            try:
                entry_count = int(conn.execute("SELECT COUNT(*) FROM entries_zh").fetchone()[0])
                meta_count = int(conn.execute("SELECT COUNT(*) FROM char_meta").fetchone()[0])
                stroke_count = int(conn.execute("SELECT COUNT(*) FROM stroke_index").fetchone()[0])
                return {
                    "ready": entry_count > 0,
                    "entryCount": entry_count,
                    "charMetaCount": meta_count,
                    "strokeCount": stroke_count,
                    "dbSizeMB": round(self.db_path.stat().st_size / (1024 * 1024), 2),
                }
            finally:
                conn.close()

    def suggest(self, q: str, limit: int = 10) -> list[dict[str, Any]]:
        q_clean = q.strip()
        if not q_clean or not self.is_ready():
            return []
        q_simp = self.to_simp(q_clean)
        with self._lock:
            conn = self._connect_ro()
            try:
                rows = conn.execute(
                    """
                    SELECT word, word_simp, MAX(pinyin) AS pinyin
                    FROM entries_zh
                    WHERE word_simp >= ? AND word_simp < ?
                    GROUP BY word_simp
                    ORDER BY length(word_simp) ASC, word_simp ASC
                    LIMIT ?
                    """,
                    (q_simp, f"{q_simp}\uffff", limit),
                ).fetchall()
                return [dict(r) for r in rows]
            finally:
                conn.close()

    def lookup_reading(self, term: str) -> str:
        clean = term.strip()
        if not clean or not self.is_ready():
            return ""
        q_simp = self.to_simp(clean)
        with self._lock:
            conn = self._connect_ro()
            try:
                row = conn.execute(
                    "SELECT pinyin FROM entries_zh WHERE word_simp = ? AND pinyin <> '' LIMIT 1",
                    (q_simp,),
                ).fetchone()
                if row:
                    return str(row["pinyin"])
                if len(clean) == 1:
                    mrow = conn.execute(
                        "SELECT pinyin FROM char_meta WHERE char = ? OR word_simp = ? LIMIT 1",
                        (clean, q_simp),
                    ).fetchone()
                    if mrow:
                        return str(mrow["pinyin"])
                return ""
            finally:
                conn.close()

    def search(
        self,
        raw_query: str,
        category: str = "",
        mode: str = "dict",
        limit: int = 30,
    ) -> dict[str, Any]:
        q = raw_query.strip()
        if not q:
            return {
                "ready": self.is_ready(),
                "query": "",
                "querySimp": "",
                "charMeta": None,
                "groups": [],
                "prefixMatches": [],
                "containsMatches": [],
                "fulltextMatches": [],
            }
        if not self.is_ready():
            return {
                "ready": False,
                "query": q,
                "querySimp": "",
                "charMeta": None,
                "groups": [],
                "prefixMatches": [],
                "containsMatches": [],
                "fulltextMatches": [],
            }

        q_simp = self.to_simp(q)
        rank_map = {name: idx for idx, name in enumerate(ZH_DICT_ORDER)}

        with self._lock:
            conn = self._connect_ro()
            try:
                char_meta = None
                if len(q) == 1:
                    m = conn.execute(
                        """
                        SELECT * FROM char_meta
                        WHERE char = ? OR word_simp = ?
                        ORDER BY CASE WHEN char = ? THEN 0 ELSE 1 END
                        LIMIT 1
                        """,
                        (q, q_simp, q),
                    ).fetchone()
                    if m:
                        char_meta = dict(m)

                if mode == "fulltext":
                    ft_matches: list[dict[str, Any]] = []
                    cat_filter = "AND e.category = ?" if category in CATEGORY_LABELS else ""
                    cat_args = (category,) if category in CATEGORY_LABELS else ()
                    if len(q_simp) >= 3:
                        fts_q = '"' + q_simp.replace('"', '""') + '"'
                        rows = conn.execute(
                            f"""
                            SELECT e.id, e.word, e.word_simp, e.pinyin, e.dict_source, e.category, e.definition
                            FROM zh_body_fts f
                            JOIN entries_zh e ON e.id = f.rowid
                            WHERE zh_body_fts MATCH ? {cat_filter}
                            LIMIT ?
                            """,
                            (fts_q, *cat_args, limit),
                        ).fetchall()
                        ft_matches = [dict(r) for r in rows]
                    else:
                        head_q = seg_cjk_query(q_simp)
                        if head_q:
                            rows = conn.execute(
                                f"""
                                SELECT e.id, e.word, e.word_simp, e.pinyin, e.dict_source, e.category, e.definition
                                FROM zh_head_fts f
                                JOIN entries_zh e ON e.id = f.rowid
                                WHERE zh_head_fts MATCH ? {cat_filter}
                                LIMIT ?
                                """,
                                (head_q, *cat_args, limit),
                            ).fetchall()
                            ft_matches = [dict(r) for r in rows]

                    return {
                        "ready": True,
                        "query": q,
                        "querySimp": q_simp,
                        "charMeta": char_meta,
                        "groups": [],
                        "prefixMatches": [],
                        "containsMatches": [],
                        "fulltextMatches": ft_matches,
                    }

                cat_clause = "AND category = ?" if category in CATEGORY_LABELS else ""
                cat_params = (category,) if category in CATEGORY_LABELS else ()

                exact_rows = [
                    dict(r)
                    for r in conn.execute(
                        f"""
                        SELECT id, word, word_simp, pinyin, dict_source, category, definition
                        FROM entries_zh
                        WHERE word_simp = ? {cat_clause}
                        LIMIT 80
                        """,
                        (q_simp, *cat_params),
                    ).fetchall()
                ]
                # Prefer entries matching exact user input character form first within same dict
                exact_rows.sort(
                    key=lambda r: (
                        rank_map.get(r["dict_source"], 999),
                        0 if r["word"] == q else 1,
                        r["id"],
                    )
                )

                grouped: dict[str, list[dict[str, Any]]] = {}
                for row in exact_rows:
                    grouped.setdefault(row["dict_source"], []).append(row)
                groups = [
                    {
                        "dict_source": src,
                        "category": items[0]["category"],
                        "category_label": CATEGORY_LABELS.get(items[0]["category"], "其他"),
                        "entries": items,
                    }
                    for src, items in sorted(grouped.items(), key=lambda kv: (rank_map.get(kv[0], 999), kv[0]))
                ]

                prefix_matches = [
                    dict(r)
                    for r in conn.execute(
                        f"""
                        SELECT word, word_simp, MAX(pinyin) AS pinyin, MIN(category) AS category
                        FROM entries_zh
                        WHERE word_simp >= ? AND word_simp < ? {cat_clause}
                        GROUP BY word_simp
                        ORDER BY length(word_simp) ASC, word_simp ASC
                        LIMIT ?
                        """,
                        (q_simp, f"{q_simp}\uffff", *cat_params, 24),
                    ).fetchall()
                    if r["word_simp"] != q_simp
                ]

                contains_matches: list[dict[str, Any]] = []
                if len(q_simp) <= 3:
                    head_q = seg_cjk_query(q_simp)
                    if head_q:
                        c_rows = conn.execute(
                            f"""
                            SELECT e.word, e.word_simp, MAX(e.pinyin) AS pinyin, MIN(e.category) AS category
                            FROM zh_head_fts f
                            JOIN entries_zh e ON e.id = f.rowid
                            WHERE zh_head_fts MATCH ? {cat_clause.replace('category', 'e.category')}
                            GROUP BY e.word_simp
                            ORDER BY length(e.word_simp) ASC, e.word_simp ASC
                            LIMIT 24
                            """,
                            (head_q, *cat_params),
                        ).fetchall()
                        seen_simp = {q_simp, *(p["word_simp"] for p in prefix_matches)}
                        contains_matches = [
                            dict(r) for r in c_rows if r["word_simp"] not in seen_simp
                        ]

                return {
                    "ready": True,
                    "query": q,
                    "querySimp": q_simp,
                    "charMeta": char_meta,
                    "groups": groups,
                    "prefixMatches": prefix_matches,
                    "containsMatches": contains_matches,
                    "fulltextMatches": [],
                }
            finally:
                conn.close()

    def lookup_stroke(self, seq: str, limit: int = 48) -> dict[str, Any]:
        clean = seq.strip()
        if not STROKE_SEQ_RE.match(clean):
            return {"seq": clean, "exact": [], "prefix": []}
        if not self.is_ready():
            return {"seq": clean, "exact": [], "prefix": []}

        with self._lock:
            conn = self._connect_ro()
            try:
                exact_rows = [
                    dict(r)
                    for r in conn.execute(
                        """
                        SELECT s.char, s.stroke_count, s.stroke_seq,
                               COALESCE(m.pinyin, '') AS pinyin, COALESCE(m.radical, '') AS radical
                        FROM stroke_index s
                        LEFT JOIN char_meta m ON m.char = s.char
                        WHERE s.stroke_seq = ?
                        ORDER BY s.char ASC
                        LIMIT 30
                        """,
                        (clean,),
                    ).fetchall()
                ]
                prefix_rows = [
                    dict(r)
                    for r in conn.execute(
                        """
                        SELECT s.char, s.stroke_count, s.stroke_seq,
                               COALESCE(m.pinyin, '') AS pinyin, COALESCE(m.radical, '') AS radical
                        FROM stroke_index s
                        LEFT JOIN char_meta m ON m.char = s.char
                        WHERE s.stroke_seq >= ? AND s.stroke_seq < ?
                        ORDER BY s.stroke_count ASC, s.stroke_seq ASC, s.char ASC
                        LIMIT ?
                        """,
                        (clean, f"{clean}\uffff", limit),
                    ).fetchall()
                    if r["stroke_seq"] != clean
                ]
                return {"seq": clean, "exact": exact_rows, "prefix": prefix_rows}
            finally:
                conn.close()
