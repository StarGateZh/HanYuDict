from __future__ import annotations

import json
import queue
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator

from app.config import DATA_DIR, DATABASE_URL, LOCAL_CARDS_DB_PATH
from app.dict_store import HanYuDictStore
from app.sm2 import compute_next_review


class HanCardsStore:
    """Persistent Chinese Study MicroCards store (PostgreSQL via DATABASE_URL or SQLite fallback)."""

    def __init__(self, dict_store: HanYuDictStore | None = None) -> None:
        self.dict_store = dict_store
        self.is_postgres = DATABASE_URL.startswith(("postgres://", "postgresql://"))
        self.backend_name = "postgres" if self.is_postgres else "sqlite"
        self.p = "%s" if self.is_postgres else "?"
        self._pg_pool: queue.LifoQueue[Any] = queue.LifoQueue(maxsize=4)
        self._sqlite_lock = threading.Lock()
        self._schema_lock = threading.Lock()
        self._schema_ready = False
        self.init_error: str | None = None

    @contextmanager
    def connection(self, *, _init_step: bool = False) -> Iterator[Any]:
        if not _init_step and not self._schema_ready:
            self.ensure_schema_and_seed(max_attempts=2)
            if not self._schema_ready and self.init_error:
                raise RuntimeError(self.init_error)
        if self.is_postgres:
            import psycopg
            from psycopg.rows import dict_row

            conn = None
            try:
                while conn is None:
                    try:
                        cand = self._pg_pool.get_nowait()
                        if cand is not None and not cand.closed:
                            try:
                                cand.execute("SELECT 1")
                                cand.rollback()
                                conn = cand
                            except Exception:
                                try:
                                    cand.close()
                                except Exception:
                                    pass
                    except queue.Empty:
                        break
                if conn is None:
                    last_exc: Exception | None = None
                    for attempt in range(2):
                        try:
                            conn = psycopg.connect(DATABASE_URL, connect_timeout=12, row_factory=dict_row)
                            break
                        except Exception as exc:
                            last_exc = exc
                            if attempt == 0:
                                time.sleep(0.8)
                    if conn is None and last_exc is not None:
                        raise last_exc
                yield conn
                try:
                    if not conn.closed:
                        conn.commit()
                        self._pg_pool.put_nowait(conn)
                        conn = None
                except queue.Full:
                    pass
            except Exception:
                if conn is not None and not conn.closed:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                raise
            finally:
                if conn is not None and not conn.closed:
                    try:
                        conn.close()
                    except Exception:
                        pass
        else:
            LOCAL_CARDS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            with self._sqlite_lock:
                conn = sqlite3.connect(str(LOCAL_CARDS_DB_PATH), check_same_thread=False)
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA journal_mode = WAL")
                conn.execute("PRAGMA synchronous = NORMAL")
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()

    def ensure_schema_and_seed(self, max_attempts: int = 4) -> None:
        if self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            for attempt in range(max_attempts):
                try:
                    self._create_tables()
                    self._seed_starter_cards_once()
                    self.init_error = None
                    self._schema_ready = True
                    return
                except Exception as exc:
                    self.init_error = str(exc)
                    if attempt < max_attempts - 1:
                        time.sleep(1.5)

    def _create_tables(self) -> None:
        with self.connection(_init_step=True) as conn:
            if self.is_postgres:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS app_meta (
                          key TEXT PRIMARY KEY,
                          value TEXT NOT NULL
                        );
                        CREATE TABLE IF NOT EXISTS han_cards (
                          id SERIAL PRIMARY KEY,
                          term TEXT NOT NULL,
                          reading TEXT NOT NULL DEFAULT '',
                          origin_meaning TEXT NOT NULL,
                          modern_meaning TEXT NOT NULL,
                          mnemonic TEXT NOT NULL DEFAULT '',
                          example TEXT NOT NULL DEFAULT '',
                          tags TEXT NOT NULL DEFAULT '',
                          interval_days INTEGER NOT NULL DEFAULT 0,
                          ease_factor DOUBLE PRECISION NOT NULL DEFAULT 2.5,
                          review_count INTEGER NOT NULL DEFAULT 0,
                          next_review_at BIGINT NOT NULL,
                          created_at BIGINT NOT NULL
                        );
                        CREATE INDEX IF NOT EXISTS idx_han_cards_next_review ON han_cards (next_review_at);
                        CREATE INDEX IF NOT EXISTS idx_han_cards_term ON han_cards (lower(term));
                        """
                    )
            else:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS app_meta (
                      key TEXT PRIMARY KEY,
                      value TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS han_cards (
                      id INTEGER PRIMARY KEY AUTOINCREMENT,
                      term TEXT NOT NULL,
                      reading TEXT NOT NULL DEFAULT '',
                      origin_meaning TEXT NOT NULL,
                      modern_meaning TEXT NOT NULL,
                      mnemonic TEXT NOT NULL DEFAULT '',
                      example TEXT NOT NULL DEFAULT '',
                      tags TEXT NOT NULL DEFAULT '',
                      interval_days INTEGER NOT NULL DEFAULT 0,
                      ease_factor REAL NOT NULL DEFAULT 2.5,
                      review_count INTEGER NOT NULL DEFAULT 0,
                      next_review_at INTEGER NOT NULL,
                      created_at INTEGER NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_han_cards_next_review ON han_cards (next_review_at);
                    CREATE INDEX IF NOT EXISTS idx_han_cards_term ON han_cards (term);
                    """
                )

    def _seed_starter_cards_once(self) -> None:
        starter_path = DATA_DIR / "starter_hancards.json"
        if not starter_path.exists():
            return
        with self.connection(_init_step=True) as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT value FROM app_meta WHERE key = {self.p}", ("starter_hancards_seeded",))
            if cur.fetchone() is not None:
                return
            cur.execute("SELECT 1 AS has_row FROM han_cards LIMIT 1")
            if cur.fetchone() is None:
                payload = json.loads(starter_path.read_text(encoding="utf-8"))
                now_sec = int(time.time())
                p = self.p
                sql = (
                    f"INSERT INTO han_cards ("
                    f"term, reading, origin_meaning, modern_meaning, mnemonic, example, tags, "
                    f"interval_days, ease_factor, review_count, next_review_at, created_at"
                    f") VALUES ({', '.join([p] * 12)})"
                )
                rows = [
                    (
                        str(c.get("term", "")).strip(),
                        str(c.get("reading", "")).strip(),
                        str(c.get("origin_meaning", "")).strip(),
                        str(c.get("modern_meaning", "")).strip(),
                        str(c.get("mnemonic", "")).strip(),
                        str(c.get("example", "")).strip(),
                        str(c.get("tags", "")).strip(),
                        int(c.get("interval_days", 0)),
                        float(c.get("ease_factor", 2.5)),
                        int(c.get("review_count", 0)),
                        int(c.get("next_review_at", now_sec)),
                        int(c.get("created_at", now_sec)),
                    )
                    for c in payload.get("cards", [])
                    if str(c.get("term", "")).strip()
                ]
                if rows:
                    cur.executemany(sql, rows)

            cur.execute(
                f"""
                INSERT INTO app_meta (key, value) VALUES ({self.p}, {self.p})
                ON CONFLICT (key) DO UPDATE SET value = excluded.value
                """,
                ("starter_hancards_seeded", "1"),
            )

    def find_card_by_term(self, term: str) -> dict[str, Any] | None:
        clean = term.strip()
        if not clean:
            return None
        p = self.p
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(
                f"SELECT * FROM han_cards WHERE lower(term) = {p} ORDER BY id DESC LIMIT 1",
                (clean.lower(),),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def list_cards(self, status: str = "all", tag: str = "", q: str = "") -> dict[str, Any]:
        now_sec = int(time.time())
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM han_cards ORDER BY next_review_at ASC, id DESC")
            all_cards = [dict(r) for r in cur.fetchall()]

        due_count = 0
        mastered_count = 0
        tag_set: set[str] = set()
        for c in all_cards:
            if int(c["next_review_at"]) <= now_sec:
                due_count += 1
            elif int(c["interval_days"]) >= 6:
                mastered_count += 1
            if c.get("tags"):
                for t in re.split(r"[,，]", c["tags"]):
                    ct = t.strip()
                    if ct:
                        tag_set.add(ct)

        q_lower = q.strip().lower()
        tag_lower = tag.strip().lower()
        filtered = []
        for c in all_cards:
            if status == "due" and int(c["next_review_at"]) > now_sec:
                continue
            if status == "mastered" and not (
                int(c["interval_days"]) >= 6 and int(c["next_review_at"]) > now_sec
            ):
                continue
            if tag_lower:
                ctags = [x.strip().lower() for x in re.split(r"[,，]", c.get("tags") or "") if x.strip()]
                if tag_lower not in ctags:
                    continue
            if q_lower:
                hay = f"{c['term']} {c['reading']} {c['origin_meaning']} {c['modern_meaning']} {c['mnemonic']} {c['tags']}".lower()
                if q_lower not in hay:
                    continue
            filtered.append(c)

        return {
            "cards": filtered,
            "dueCount": due_count,
            "masteredCount": mastered_count,
            "totalCount": len(all_cards),
            "tags": sorted(tag_set),
        }

    def create_card(self, payload: dict[str, Any]) -> dict[str, Any]:
        now_sec = int(time.time())
        p = self.p
        term = payload["term"].strip()
        reading = str(payload.get("reading") or "").strip()
        if not reading and self.dict_store:
            reading = self.dict_store.lookup_reading(term)
        params = (
            term,
            reading,
            payload.get("origin_meaning", ""),
            payload.get("modern_meaning", ""),
            payload.get("mnemonic", ""),
            payload.get("example", ""),
            payload.get("tags", ""),
            now_sec,
            now_sec,
        )
        with self.connection() as conn:
            cur = conn.cursor()
            if self.is_postgres:
                cur.execute(
                    f"""
                    INSERT INTO han_cards (
                      term, reading, origin_meaning, modern_meaning, mnemonic, example, tags,
                      interval_days, ease_factor, review_count, next_review_at, created_at
                    ) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, 0, 2.5, 0, {p}, {p})
                    RETURNING *
                    """,
                    params,
                )
                return dict(cur.fetchone())
            cur.execute(
                f"""
                INSERT INTO han_cards (
                  term, reading, origin_meaning, modern_meaning, mnemonic, example, tags,
                  interval_days, ease_factor, review_count, next_review_at, created_at
                ) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, 0, 2.5, 0, {p}, {p})
                """,
                params,
            )
            cur.execute("SELECT * FROM han_cards WHERE id = ?", (cur.lastrowid,))
            return dict(cur.fetchone())

    def batch_upsert_cards(self, items: list[dict[str, Any]], duplicate_mode: str = "skip") -> dict[str, int]:
        cleaned: list[dict[str, str]] = []
        for item in items[:200]:
            if not isinstance(item, dict):
                continue
            term = str(item.get("term") or item.get("word") or "").strip()
            orig = str(item.get("origin_meaning") or item.get("old_meaning") or "").strip()
            mod = str(item.get("modern_meaning") or item.get("new_meaning") or "").strip()
            if not term or (not orig and not mod):
                continue
            cleaned.append({
                "term": term,
                "reading": str(item.get("reading") or item.get("phonetic") or "").strip(),
                "origin_meaning": orig,
                "modern_meaning": mod,
                "mnemonic": str(item.get("mnemonic") or "").strip(),
                "example": str(item.get("example") or "").strip(),
                "tags": str(item.get("tags") or "").strip(),
            })

        if not cleaned:
            return {"inserted": 0, "updated": 0, "skipped": 0, "total": 0}

        now_sec = int(time.time())
        p = self.p
        inserted = 0
        updated = 0
        skipped = 0

        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM han_cards")
            existing_by_term: dict[str, dict[str, Any]] = {}
            for row in cur.fetchall():
                r = dict(row)
                existing_by_term[r["term"].strip().lower()] = r

            for item in cleaned:
                key = item["term"].lower()
                reading = item["reading"]
                if not reading and self.dict_store:
                    reading = self.dict_store.lookup_reading(item["term"])
                existing = existing_by_term.get(key)

                if existing:
                    if duplicate_mode != "merge":
                        skipped += 1
                        continue
                    merged_tags = existing.get("tags") or ""
                    if item["tags"]:
                        parts = [t.strip() for t in re.split(r"[,，]", merged_tags) if t.strip()]
                        for t in re.split(r"[,，]", item["tags"]):
                            ct = t.strip()
                            if ct and ct not in parts:
                                parts.append(ct)
                        merged_tags = ", ".join(parts)

                    cur.execute(
                        f"""
                        UPDATE han_cards
                        SET reading = {p}, origin_meaning = {p}, modern_meaning = {p},
                            mnemonic = {p}, example = {p}, tags = {p}
                        WHERE id = {p}
                        """,
                        (
                            reading or existing.get("reading") or "",
                            item["origin_meaning"] or existing.get("origin_meaning") or "",
                            item["modern_meaning"] or existing.get("modern_meaning") or "",
                            item["mnemonic"] or existing.get("mnemonic") or "",
                            item["example"] or existing.get("example") or "",
                            merged_tags,
                            existing["id"],
                        ),
                    )
                    updated += 1
                else:
                    cur.execute(
                        f"""
                        INSERT INTO han_cards (
                          term, reading, origin_meaning, modern_meaning, mnemonic, example, tags,
                          interval_days, ease_factor, review_count, next_review_at, created_at
                        ) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, 0, 2.5, 0, {p}, {p})
                        """,
                        (
                            item["term"],
                            reading,
                            item["origin_meaning"],
                            item["modern_meaning"],
                            item["mnemonic"],
                            item["example"],
                            item["tags"],
                            now_sec,
                            now_sec,
                        ),
                    )
                    existing_by_term[key] = {"id": -1, **item}
                    inserted += 1

        return {"inserted": inserted, "updated": updated, "skipped": skipped, "total": inserted + updated}

    def bulk_update_cards(self, card_ids: list[int], action: str, tag: str = "") -> dict[str, int]:
        clean_ids = sorted({int(x) for x in card_ids if int(x) > 0})[:500]
        if not clean_ids:
            return {"affected": 0}
        p = self.p
        placeholders = ", ".join(p for _ in clean_ids)
        now_sec = int(time.time())

        with self.connection() as conn:
            cur = conn.cursor()
            if action == "delete":
                cur.execute(f"DELETE FROM han_cards WHERE id IN ({placeholders})", tuple(clean_ids))
                return {"affected": cur.rowcount}
            if action == "reset_due":
                cur.execute(
                    f"UPDATE han_cards SET next_review_at = {p} WHERE id IN ({placeholders})",
                    (now_sec, *clean_ids),
                )
                return {"affected": cur.rowcount}
            if action == "add_tag":
                new_tags = [t.strip() for t in re.split(r"[,，]", tag) if t.strip()]
                if not new_tags:
                    raise ValueError("请填写要添加的标签")
                cur.execute(f"SELECT id, tags FROM han_cards WHERE id IN ({placeholders})", tuple(clean_ids))
                rows = [dict(r) for r in cur.fetchall()]
                affected = 0
                for row in rows:
                    parts = [t.strip() for t in re.split(r"[,，]", row.get("tags") or "") if t.strip()]
                    changed = False
                    for nt in new_tags:
                        if nt not in parts:
                            parts.append(nt)
                            changed = True
                    if changed:
                        cur.execute(f"UPDATE han_cards SET tags = {p} WHERE id = {p}", (", ".join(parts), row["id"]))
                        affected += 1
                return {"affected": affected}

        raise ValueError("不支持的批量操作")

    def update_card(self, card_id: int, body: dict[str, Any]) -> dict[str, Any] | None:
        p = self.p
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT * FROM han_cards WHERE id = {p}", (card_id,))
            row = cur.fetchone()
            if row is None:
                return None
            existing = dict(row)
            term = str(body.get("term", existing["term"])).strip()
            if not term:
                raise ValueError("字词不能为空")

            cur.execute(
                f"""
                UPDATE han_cards
                SET term = {p}, reading = {p}, origin_meaning = {p}, modern_meaning = {p},
                    mnemonic = {p}, example = {p}, tags = {p}
                WHERE id = {p}
                """,
                (
                    term,
                    str(body.get("reading", existing["reading"])).strip(),
                    str(body.get("origin_meaning", existing["origin_meaning"])).strip(),
                    str(body.get("modern_meaning", existing["modern_meaning"])).strip(),
                    str(body.get("mnemonic", existing["mnemonic"])).strip(),
                    str(body.get("example", existing["example"])).strip(),
                    str(body.get("tags", existing["tags"])).strip(),
                    card_id,
                ),
            )
            cur.execute(f"SELECT * FROM han_cards WHERE id = {p}", (card_id,))
            return dict(cur.fetchone())

    def delete_card(self, card_id: int) -> bool:
        p = self.p
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(f"DELETE FROM han_cards WHERE id = {p}", (card_id,))
            return cur.rowcount > 0

    def review_card(self, card_id: int, rating: str) -> dict[str, Any] | None:
        p = self.p
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(f"SELECT * FROM han_cards WHERE id = {p}", (card_id,))
            row = cur.fetchone()
            if row is None:
                return None
            nxt = compute_next_review(dict(row), rating)
            cur.execute(
                f"""
                UPDATE han_cards
                SET interval_days = {p}, ease_factor = {p}, review_count = {p}, next_review_at = {p}
                WHERE id = {p}
                """,
                (nxt["interval_days"], nxt["ease_factor"], nxt["review_count"], nxt["next_review_at"], card_id),
            )
            cur.execute(f"SELECT * FROM han_cards WHERE id = {p}", (card_id,))
            return {"card": dict(cur.fetchone()), "intervalLabel": nxt["intervalLabel"]}

    def export_cards(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM han_cards ORDER BY id ASC")
            return [dict(r) for r in cur.fetchall()]

    def import_cards(self, cards: list[dict[str, Any]], mode: str = "merge") -> dict[str, int]:
        now_sec = int(time.time())
        p = self.p
        inserted = 0
        updated = 0
        with self.connection() as conn:
            cur = conn.cursor()
            existing_by_term: dict[str, int] = {}
            if mode == "replace":
                cur.execute("DELETE FROM han_cards")
            else:
                cur.execute("SELECT id, lower(term) AS t FROM han_cards")
                for row in cur.fetchall():
                    r = dict(row)
                    existing_by_term[r["t"]] = int(r["id"])

            for item in cards:
                if not isinstance(item, dict):
                    continue
                term = str(item.get("term") or item.get("word") or "").strip()
                if not term:
                    continue
                reading = str(item.get("reading") or item.get("phonetic") or "").strip()
                origin_meaning = str(item.get("origin_meaning") or item.get("old_meaning") or "").strip()
                modern_meaning = str(item.get("modern_meaning") or item.get("new_meaning") or "").strip()
                mnemonic = str(item.get("mnemonic") or "").strip()
                example = str(item.get("example") or "").strip()
                tags = str(item.get("tags") or "").strip()
                interval_days = int(item.get("interval_days") or 0)
                ease_factor = float(item.get("ease_factor") or 2.5)
                review_count = int(item.get("review_count") or 0)
                next_review_at = int(item.get("next_review_at") or now_sec)
                created_at = int(item.get("created_at") or now_sec)

                existing_id = existing_by_term.get(term.lower()) if mode == "merge" else None
                if existing_id:
                    cur.execute(
                        f"""
                        UPDATE han_cards
                        SET reading = {p}, origin_meaning = {p}, modern_meaning = {p}, mnemonic = {p},
                            example = {p}, tags = {p}, interval_days = {p}, ease_factor = {p},
                            review_count = {p}, next_review_at = {p}
                        WHERE id = {p}
                        """,
                        (
                            reading, origin_meaning, modern_meaning, mnemonic, example, tags,
                            interval_days, ease_factor, review_count, next_review_at, existing_id,
                        ),
                    )
                    updated += 1
                else:
                    cur.execute(
                        f"""
                        INSERT INTO han_cards (
                          term, reading, origin_meaning, modern_meaning, mnemonic, example, tags,
                          interval_days, ease_factor, review_count, next_review_at, created_at
                        ) VALUES ({', '.join([p] * 12)})
                        """,
                        (
                            term, reading, origin_meaning, modern_meaning, mnemonic, example, tags,
                            interval_days, ease_factor, review_count, next_review_at, created_at,
                        ),
                    )
                    inserted += 1

            cur.execute(
                f"""
                INSERT INTO app_meta (key, value) VALUES ({p}, {p})
                ON CONFLICT (key) DO UPDATE SET value = excluded.value
                """,
                ("starter_hancards_seeded", "1"),
            )
        return {"inserted": inserted, "updated": updated, "imported": inserted + updated, "total": inserted + updated}
