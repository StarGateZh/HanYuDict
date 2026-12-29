from __future__ import annotations

import json
import re
import sqlite3
import threading
import unicodedata
from pathlib import Path
from typing import Any

from app.config import CATEGORY_LABELS, HANYU_DB_PATH, T2S_MAP_PATH, ZH_DICT_ORDER
from app.guided_learning import get_word_family

NON_WORD_RE = re.compile(r"[^\w\u4e00-\u9fff]+")
HTML_STRIP_RE = re.compile(r"<[^>]+>")
STROKE_SEQ_RE = re.compile(r"^[1-5]{1,30}$")
ASCII_PINYIN_RE = re.compile(r"^[a-zA-Z\s'·\-]+$")


def normalize_pinyin_query(text: str) -> str:
    cleaned = text.replace("ü", "u").replace("Ü", "u").replace("v", "u").replace("V", "u").lower()
    decomposed = unicodedata.normalize("NFKD", cleaned)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z]+", "", stripped)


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
    """Read-only SQLite (B-Tree + T2S + Pinyin + FTS5 + Stroke) query engine for 28 Chinese dictionaries."""

    def __init__(self, db_path: Path = HANYU_DB_PATH, t2s_path: Path = T2S_MAP_PATH) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._t2s_trans = self._load_t2s(t2s_path)
        self._has_pinyin_col: bool | None = None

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

    def _supports_pinyin_ascii(self, conn: sqlite3.Connection) -> bool:
        if self._has_pinyin_col is None:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(entries_zh)").fetchall()}
            self._has_pinyin_col = "pinyin_ascii" in cols
        return self._has_pinyin_col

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

    def _suggest_pinyin(self, conn: sqlite3.Connection, q_clean: str, limit: int) -> list[dict[str, Any]]:
        if not self._supports_pinyin_ascii(conn):
            return []
        py_norm = normalize_pinyin_query(q_clean)
        if len(py_norm) < 2:
            return []
        exact_rows = conn.execute(
            """
            SELECT word, word_simp, MAX(pinyin) AS pinyin
            FROM entries_zh
            WHERE pinyin_ascii <> '' AND pinyin_ascii = ?
            GROUP BY word_simp
            ORDER BY length(word_simp) ASC
            LIMIT ?
            """,
            (py_norm, max(limit, 24)),
        ).fetchall()
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        for r in exact_rows:
            ws = r["word_simp"]
            if ws not in seen:
                seen.add(ws)
                results.append(dict(r))

        if len(results) < limit:
            prefix_rows = conn.execute(
                """
                SELECT word, word_simp, pinyin
                FROM entries_zh
                WHERE pinyin_ascii <> '' AND pinyin_ascii > ? AND pinyin_ascii < ?
                ORDER BY pinyin_ascii ASC
                LIMIT ?
                """,
                (py_norm, f"{py_norm}\uffff", max(limit * 10, 120)),
            ).fetchall()
            deduped_prefix: list[dict[str, Any]] = []
            for r in prefix_rows:
                ws = r["word_simp"]
                if ws in seen:
                    continue
                seen.add(ws)
                deduped_prefix.append({"word": r["word"], "word_simp": ws, "pinyin": r["pinyin"]})
            deduped_prefix.sort(key=lambda item: (len(item["word_simp"]), len(item["pinyin"])))
            results.extend(deduped_prefix[: max(0, limit - len(results))])

        if len(results) < limit:
            mrows = conn.execute(
                """
                SELECT char AS word, word_simp, pinyin
                FROM char_meta
                WHERE pinyin_ascii <> '' AND pinyin_ascii >= ? AND pinyin_ascii < ?
                ORDER BY CASE WHEN pinyin_ascii = ? THEN 0 ELSE 1 END, strokes ASC
                LIMIT ?
                """,
                (py_norm, f"{py_norm}\uffff", py_norm, limit * 2),
            ).fetchall()
            for mr in mrows:
                if mr["word_simp"] not in seen:
                    seen.add(mr["word_simp"])
                    results.append(dict(mr))
                    if len(results) >= limit:
                        break
        return results[:limit]

    def suggest(self, q: str, limit: int = 10) -> list[dict[str, Any]]:
        q_clean = q.strip()
        if not q_clean or not self.is_ready():
            return []
        with self._lock:
            conn = self._connect_ro()
            try:
                if ASCII_PINYIN_RE.match(q_clean):
                    py_hits = self._suggest_pinyin(conn, q_clean, limit)
                    if py_hits:
                        return py_hits

                q_simp = self.to_simp(q_clean)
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
                "wordFamily": None,
                "pinyinMatches": [],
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
                "wordFamily": None,
                "pinyinMatches": [],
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
                        "wordFamily": get_word_family(q, q_simp),
                        "pinyinMatches": [],
                        "groups": [],
                        "prefixMatches": [],
                        "containsMatches": [],
                        "fulltextMatches": ft_matches,
                    }

                pinyin_matches: list[dict[str, Any]] = []
                effective_q = q
                effective_simp = q_simp
                if ASCII_PINYIN_RE.match(q):
                    pinyin_matches = self._suggest_pinyin(conn, q, 24)
                    if pinyin_matches:
                        effective_q = pinyin_matches[0]["word"]
                        effective_simp = pinyin_matches[0]["word_simp"]
                        if len(effective_q) == 1:
                            m = conn.execute(
                                "SELECT * FROM char_meta WHERE char = ? OR word_simp = ? LIMIT 1",
                                (effective_q, effective_simp),
                            ).fetchone()
                            if m:
                                char_meta = dict(m)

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
                        (effective_simp, *cat_params),
                    ).fetchall()
                ]
                exact_rows.sort(
                    key=lambda r: (
                        rank_map.get(r["dict_source"], 999),
                        0 if r["word"] == effective_q else 1,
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
                        (effective_simp, f"{effective_simp}\uffff", *cat_params, 24),
                    ).fetchall()
                    if r["word_simp"] != effective_simp
                ]

                contains_matches: list[dict[str, Any]] = []
                if len(effective_simp) <= 3 and not ASCII_PINYIN_RE.match(effective_simp):
                    head_q = seg_cjk_query(effective_simp)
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
                        seen_simp = {effective_simp, *(p["word_simp"] for p in prefix_matches)}
                        contains_matches = [
                            dict(r) for r in c_rows if r["word_simp"] not in seen_simp
                        ]

                return {
                    "ready": True,
                    "query": effective_q,
                    "rawQuery": q,
                    "resolvedFromPinyin": bool(pinyin_matches and effective_q != q),
                    "querySimp": effective_simp,
                    "charMeta": char_meta,
                    "wordFamily": get_word_family(effective_q, effective_simp),
                    "pinyinMatches": pinyin_matches,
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
