#!/usr/bin/env python3
"""Compile sharded .jsonl.gz seeds into a read-only SQLite database with B-Tree, T2S, Pinyin, Stroke & FTS5 indexes."""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sqlite3
import time
import unicodedata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HTML_STRIP_RE = re.compile(r"<[^>]+>")
NON_WORD_RE = re.compile(r"[^\w\u4e00-\u9fff]+")
PINYIN_SPLIT_RE = re.compile(r"[,，、/;；|]")
NON_ASCII_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_pinyin_ascii(pinyin: str) -> str:
    """Convert tone-marked Mandarin pinyin into lowercase tone-free ASCII (e.g. 'làn shāng' -> 'lanshang')."""
    if not pinyin:
        return ""
    first = PINYIN_SPLIT_RE.split(pinyin.strip())[0]
    cleaned = first.replace("ü", "u").replace("Ü", "u").replace("v", "u").replace("V", "u").lower()
    decomposed = unicodedata.normalize("NFKD", cleaned)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return NON_ASCII_ALNUM_RE.sub("", stripped)


def seg_cjk_ngrams(text: str) -> str:
    clean = NON_WORD_RE.sub(" ", text).strip()
    tokens: list[str] = []
    for part in clean.split():
        if any("\u4e00" <= ch <= "\u9fff" for ch in part):
            chars = list(part)
            tokens.extend(chars)
            for i in range(len(chars) - 1):
                tokens.append(chars[i] + chars[i + 1])
        else:
            tokens.append(part)
    return " ".join(tokens)


def load_t2s_trans(t2s_path: Path) -> dict[int, str]:
    mapping = json.loads(t2s_path.read_text(encoding="utf-8"))
    return str.maketrans(mapping)


def compile_database(seed_dir: Path, out_db: Path, t2s_path: Path) -> None:
    t0 = time.perf_counter()
    t2s_trans = load_t2s_trans(t2s_path)

    shards = sorted(seed_dir.glob("zh_seed*.jsonl.gz"))
    if not shards:
        raise FileNotFoundError(f"No zh_seed*.jsonl.gz found in {seed_dir}")

    out_db.parent.mkdir(parents=True, exist_ok=True)
    if out_db.exists():
        out_db.unlink()

    conn = sqlite3.connect(str(out_db))
    conn.executescript(
        """
        PRAGMA journal_mode = OFF;
        PRAGMA synchronous = OFF;
        PRAGMA temp_store = MEMORY;
        PRAGMA cache_size = -64000;

        CREATE TABLE entries_zh (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          word TEXT NOT NULL,
          word_simp TEXT NOT NULL,
          pinyin TEXT NOT NULL DEFAULT '',
          pinyin_ascii TEXT NOT NULL DEFAULT '',
          dict_source TEXT NOT NULL,
          category TEXT NOT NULL,
          definition TEXT NOT NULL
        );

        CREATE TABLE char_meta (
          char TEXT PRIMARY KEY,
          word_simp TEXT NOT NULL,
          pinyin TEXT NOT NULL DEFAULT '',
          pinyin_ascii TEXT NOT NULL DEFAULT '',
          zhuyin TEXT NOT NULL DEFAULT '',
          strokes INTEGER NOT NULL DEFAULT 0,
          radical TEXT NOT NULL DEFAULT '',
          stroke_seq TEXT NOT NULL DEFAULT '',
          unicode_hex TEXT NOT NULL DEFAULT '',
          gbk_hex TEXT NOT NULL DEFAULT '',
          zhengma TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE stroke_index (
          stroke_seq TEXT NOT NULL,
          char TEXT NOT NULL,
          stroke_count INTEGER NOT NULL,
          PRIMARY KEY (stroke_seq, char)
        );

        CREATE VIRTUAL TABLE zh_head_fts USING fts5(
          head_tokens,
          content='',
          tokenize='unicode61',
          detail='none'
        );

        CREATE VIRTUAL TABLE zh_body_fts USING fts5(
          body_plain,
          content='',
          tokenize='trigram',
          detail='none'
        );
        """
    )

    batch_e: list[tuple[str, str, str, str, str, str, str]] = []
    batch_hf: list[tuple[int, str]] = []
    batch_bf: list[tuple[int, str]] = []
    rowid = 0

    for shard in shards:
        with gzip.open(shard, "rt", encoding="utf-8") as gz:
            for line in gz:
                if not line.strip():
                    continue
                obj = json.loads(line)
                rowid += 1
                w = obj["word"]
                w_lower = w.lower()
                ws = w_lower.translate(t2s_trans)
                py = obj.get("pinyin", "")
                py_ascii = normalize_pinyin_ascii(py)
                d = obj["definition"]
                batch_e.append((
                    w,
                    ws,
                    py,
                    py_ascii,
                    obj["dict_source"],
                    obj.get("category", "base"),
                    d,
                ))
                head_txt = ws if ws == w_lower else f"{ws} {w_lower}"
                batch_hf.append((rowid, seg_cjk_ngrams(head_txt)))
                plain = HTML_STRIP_RE.sub(" ", d)
                batch_bf.append((rowid, f"{ws} {plain}"))

                if len(batch_e) >= 20000:
                    conn.executemany(
                        "INSERT INTO entries_zh (word, word_simp, pinyin, pinyin_ascii, dict_source, category, definition) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        batch_e,
                    )
                    conn.executemany("INSERT INTO zh_head_fts (rowid, head_tokens) VALUES (?, ?)", batch_hf)
                    conn.executemany("INSERT INTO zh_body_fts (rowid, body_plain) VALUES (?, ?)", batch_bf)
                    batch_e.clear()
                    batch_hf.clear()
                    batch_bf.clear()

    if batch_e:
        conn.executemany(
            "INSERT INTO entries_zh (word, word_simp, pinyin, pinyin_ascii, dict_source, category, definition) VALUES (?, ?, ?, ?, ?, ?, ?)",
            batch_e,
        )
        conn.executemany("INSERT INTO zh_head_fts (rowid, head_tokens) VALUES (?, ?)", batch_hf)
        conn.executemany("INSERT INTO zh_body_fts (rowid, body_plain) VALUES (?, ?)", batch_bf)

    meta_path = seed_dir / "char_meta_seed.jsonl.gz"
    if meta_path.exists():
        metas = []
        with gzip.open(meta_path, "rt", encoding="utf-8") as gz:
            for line in gz:
                if not line.strip():
                    continue
                m = json.loads(line)
                ch = m["char"]
                py = m.get("pinyin", "")
                metas.append((
                    ch,
                    ch.translate(t2s_trans),
                    py,
                    normalize_pinyin_ascii(py),
                    m.get("zhuyin", ""),
                    int(m.get("strokes") or 0),
                    m.get("radical", ""),
                    m.get("stroke_seq", ""),
                    m.get("unicode_hex", ""),
                    m.get("gbk_hex", ""),
                    m.get("zhengma", ""),
                ))
        conn.executemany(
            "INSERT OR REPLACE INTO char_meta (char, word_simp, pinyin, pinyin_ascii, zhuyin, strokes, radical, stroke_seq, unicode_hex, gbk_hex, zhengma) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            metas,
        )

    stroke_path = seed_dir / "stroke_seed.jsonl.gz"
    if stroke_path.exists():
        strokes = []
        with gzip.open(stroke_path, "rt", encoding="utf-8") as gz:
            for line in gz:
                if not line.strip():
                    continue
                s = json.loads(line)
                strokes.append((s["stroke_seq"], s["char"], int(s.get("stroke_count") or len(s["stroke_seq"]))))
        conn.executemany(
            "INSERT OR IGNORE INTO stroke_index (stroke_seq, char, stroke_count) VALUES (?, ?, ?)",
            strokes,
        )

    conn.executescript(
        """
        CREATE INDEX idx_zh_word ON entries_zh (word);
        CREATE INDEX idx_zh_simp ON entries_zh (word_simp);
        CREATE INDEX idx_zh_pinyin_ascii ON entries_zh (pinyin_ascii, word_simp) WHERE pinyin_ascii <> '';
        CREATE INDEX idx_char_meta_simp ON char_meta (word_simp);
        CREATE INDEX idx_char_meta_pinyin ON char_meta (pinyin_ascii) WHERE pinyin_ascii <> '';
        CREATE INDEX idx_stroke_seq ON stroke_index (stroke_seq, stroke_count, char);
        PRAGMA optimize;
        """
    )
    conn.commit()
    conn.close()

    mb = out_db.stat().st_size / (1024 * 1024)
    print(f"Compiled {rowid:,} entries into {out_db} ({mb:.2f} MB) in {time.perf_counter() - t0:.2f}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile Chinese SQLite dictionary DB with FTS5.")
    parser.add_argument("--seed-dir", type=Path, default=PROJECT_ROOT / "data")
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "data" / "hanyu_dict.db")
    parser.add_argument("--t2s", type=Path, default=PROJECT_ROOT / "app" / "t2s_map.json")
    args = parser.parse_args()
    compile_database(args.seed_dir, args.out, args.t2s)


if __name__ == "__main__":
    main()
