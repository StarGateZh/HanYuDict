#!/usr/bin/env python3
"""Stage 1: Extract & clean 28 Chinese Lingoes (.ld2) dictionaries into sharded gzip seeds.

Generates:
  - zh_seed_01..06.jsonl.gz   (<= 25 MB each, safe for GitHub)
  - char_meta_seed.jsonl.gz   (stroke count, radical, stroke order, Unicode/GBK, Zhengma)
  - stroke_seed.jsonl.gz      (five-stroke sequence -> character lookup)
"""

from __future__ import annotations

import argparse
import gzip
import html
import json
import re
import struct
import time
import zlib
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "zh_dict_config.json"

XML_TOKEN_RE = re.compile(
    r'<(/?)([A-Za-z0-9_\u0080-\u024F]+)(?:\s+(?:"[^"]*"|\'[^\']*\'|[^"\'>/]+|/+(?!>))*)?\s*(/?)>'
)
CTRL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
PLACEHOLDER_Q_RE = re.compile(r"^\?+$")
DOUBLE_ESC_RE = re.compile(r"&amp;(lt|gt|amp|quot);")
EMPTY_LABEL_LINE_RE = re.compile(r"【(?:示例|近义词|反义词|出处|语法|谜面|谜底)】[：:]\s*(?=<br>|</p>|$)")
DICT_LINK_RE = re.compile(r'<a[^>]*href=["\']?dict://[^"\'>]*["\']?[^>]*>(.*?)</a>', re.IGNORECASE)
PINYIN_LINE_RE = re.compile(
    r"^(?=.*[a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜüńňǹê̄ếê̌ề])"
    r"[a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜüńňǹê̄ếê̌ề0-9\s·\-－,，、/']+$"
)

STROKE_WORD_RE = re.compile(r"^[1-5]+$")
STROKE_TARGET_RE = re.compile(r"<Y>(.*?)</Y>")
META_ZHENGMA_RE = re.compile(r"郑码[：:]\s*([A-Z0-9]+)")
META_UNICODE_RE = re.compile(r"U[：:]\s*([0-9A-Fa-f]+)")
META_GBK_RE = re.compile(r"GBK[：:]\s*([0-9A-Fa-f]+)")
META_STROKES_RE = re.compile(r"笔画数[：:]\s*(\d+)")
META_RADICAL_RE = re.compile(r"部首[：:]\s*([^，,\s<]+)")
META_ORDER_RE = re.compile(r"笔顺编号[：:]\s*([1-5]+)")
PINYIN_M_RE = re.compile(r'<M[^>]*V=["\']PY["\'][^>]*>(.*?)</M>')
ZHUYIN_M_RE = re.compile(r'<M[^>]*V=["\']ZY["\'][^>]*>(.*?)</M>')


def load_config(config_path: Path) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def detect_best_encoding(slices: list[bytes]) -> str:
    candidates = ("utf-8", "utf-16-le", "utf-16-be")
    best_enc = "utf-8"
    best_score = (10**9, 10**9, 0)
    for enc in candidates:
        decode_errors = 0
        control_chars = 0
        valid_chars = 0
        for chunk in slices:
            if not chunk:
                continue
            if enc.startswith("utf-16") and len(chunk) % 2 != 0:
                decode_errors += 10
                continue
            try:
                text = chunk.decode(enc)
            except UnicodeDecodeError:
                decode_errors += 1
                continue
            for ch in text:
                code = ord(ch)
                if code < 0x20 or (0xE000 <= code <= 0xF8FF) or code > 0xFFFF:
                    control_chars += 1
                elif 0x20 <= code < 0x7F or 0x4E00 <= code <= 0x9FFF:
                    valid_chars += 1
        score = (decode_errors, control_chars, -valid_chars)
        if score < best_score:
            best_score = score
            best_enc = enc
    return best_enc


def unpack_ld2_streams(ld2_path: Path) -> tuple[bytes, bytes, bytes, int]:
    data = ld2_path.read_bytes()
    if len(data) < 0x64 or data[:4] != b"?LD2":
        raise ValueError(f"Unsupported or invalid LD2 file: {ld2_path.name}")
    info_offset = struct.unpack_from("<I", data, 0x5C)[0]
    pos = info_offset + 0x60
    dict_type, _limit, offset_index_len, words_idx_len, words_len, xml_len, _defs_len = (
        struct.unpack_from("<7I", data, pos)
    )
    if dict_type != 3:
        raise ValueError(f"Unsupported LD2 type={dict_type} in {ld2_path.name}")
    stream_hdr_pos = pos + 28 + offset_index_len
    total_uncomp, block_size = struct.unpack_from("<2I", data, stream_hdr_pos)
    n_chunks = (total_uncomp + block_size - 1) // block_size
    chunk_offsets = struct.unpack_from(f"<{n_chunks + 1}I", data, stream_hdr_pos + 8)
    stream_base = stream_hdr_pos + 8 + (n_chunks + 1) * 4
    raw = b"".join(
        zlib.decompress(data[stream_base + chunk_offsets[i] : stream_base + chunk_offsets[i + 1]])
        for i in range(n_chunks)
    )
    words_idx = raw[:words_idx_len]
    words_buf = raw[words_idx_len : words_idx_len + words_len]
    xml_buf = raw[words_idx_len + words_len : words_idx_len + words_len + xml_len]
    entry_count = (words_idx_len // 10) - 1
    return words_idx, words_buf, xml_buf, entry_count


def post_clean_html(def_html: str) -> str:
    cleaned = DICT_LINK_RE.sub(r"<a>\1</a>", def_html)
    cleaned = EMPTY_LABEL_LINE_RE.sub("", cleaned)
    cleaned = re.sub(r"(?:<br>\s*){2,}", "<br>", cleaned)
    cleaned = re.sub(r"<p>\s*(?:<br>\s*)+", "<p>", cleaned)
    cleaned = re.sub(r"(?:<br>\s*)+</p>", "</p>", cleaned)
    cleaned = re.sub(r"<p>\s*</p>", "", cleaned)
    cleaned = re.sub(r'<div class="rl">\s*</div>', "", cleaned)
    cleaned = MULTI_SPACE_RE.sub(" ", cleaned)
    return cleaned.strip()


def clean_ld2_xml(xml_str: str) -> tuple[str, str]:
    if not xml_str:
        return "", ""
    xml_str = DOUBLE_ESC_RE.sub(r"&\1;", xml_str)

    phonetics: list[str] = []
    html_parts: list[str] = []
    in_head = False
    in_phonetic = False
    in_xref = False
    in_p = False
    in_y_syn = False
    in_z_ant = False
    pending_space_in_n = False
    current_buf: list[str] = []
    syns: list[str] = []
    ants: list[str] = []

    pos = 0
    for match in XML_TOKEN_RE.finditer(xml_str):
        start, end = match.span()
        if start > pos:
            raw_text = xml_str[pos:start]
            if in_phonetic or in_z_ant or in_y_syn or in_xref:
                current_buf.append(raw_text)
            elif not in_head:
                if pending_space_in_n and raw_text and not raw_text[0].isspace():
                    html_parts.append(" ")
                pending_space_in_n = False
                html_parts.append(html.escape(raw_text, quote=False))
        pos = end

        is_close = match.group(1) == "/"
        tag = match.group(2)
        is_self = match.group(3) == "/"

        if tag == "H":
            if not is_self:
                in_head = not is_close
        elif tag == "M":
            if not is_close and not is_self:
                in_phonetic = True
                current_buf.clear()
            elif is_close:
                in_phonetic = False
                ph = "".join(current_buf).strip("/ ").strip()
                if ph and ph not in phonetics:
                    phonetics.append(ph)
                current_buf.clear()
        elif tag == "y":
            if not is_close and not is_self:
                in_y_syn = True
                current_buf.clear()
            elif is_close:
                in_y_syn = False
                txt = "".join(current_buf).strip()
                current_buf.clear()
                if txt:
                    syns.append(txt)
        elif tag == "Z":
            if not is_close and not is_self:
                in_z_ant = True
                current_buf.clear()
            elif is_close:
                in_z_ant = False
                txt = "".join(current_buf).strip()
                current_buf.clear()
                if txt:
                    ants.append(txt)
        elif tag == "N":
            if not is_close and not is_self:
                pending_space_in_n = False
                html_parts.append("<p>")
            elif is_close:
                pending_space_in_n = False
                if syns:
                    html_parts.append(
                        "<b>[近义]</b> " + "、".join(f"<a>{html.escape(s, quote=False)}</a>" for s in syns)
                    )
                    syns.clear()
                if ants:
                    if html_parts and not html_parts[-1].endswith("<p>"):
                        html_parts.append("<br>")
                    html_parts.append(
                        "<b>[反义]</b> " + "、".join(f"<a>{html.escape(a, quote=False)}</a>" for a in ants)
                    )
                    ants.clear()
                html_parts.append("</p>")
        elif tag == "P":
            if not is_close and not is_self:
                in_p = True
                html_parts.append("<i>")
            elif is_close:
                in_p = False
                html_parts.append("</i>")
                pending_space_in_n = True
        elif tag == "U" and not in_p:
            if not is_close and not is_self:
                html_parts.append("<i>")
            elif is_close:
                html_parts.append("</i>")
                pending_space_in_n = True
        elif tag == "x":
            if not is_close and not is_self:
                html_parts.append("<b>")
            elif is_close:
                html_parts.append("</b>")
                pending_space_in_n = True
        elif tag == "Q":
            if not is_close and not is_self and pending_space_in_n:
                html_parts.append(" ")
                pending_space_in_n = False
            elif is_close:
                pending_space_in_n = True
        elif tag == "Y":
            if not is_close and not is_self:
                in_xref = True
                current_buf.clear()
            elif is_close:
                in_xref = False
                word_txt = "".join(current_buf).strip()
                current_buf.clear()
                if word_txt:
                    if in_y_syn:
                        syns.append(word_txt)
                    else:
                        html_parts.append(f"<a>{html.escape(word_txt, quote=False)}</a>")
        elif tag == "a":
            if not is_close and not is_self and not in_y_syn:
                html_parts.append("<a>")
            elif is_close and not in_y_syn:
                html_parts.append("</a>")
        elif tag == "R":
            if not is_close and not is_self:
                html_parts.append('<div class="rl">')
            elif is_close:
                html_parts.append("</div>")
        elif tag in ("n", "u"):
            html_parts.append("<br>")
            pending_space_in_n = False
        elif tag == "t":
            html_parts.append(" — ")
            pending_space_in_n = False
        elif tag == "m":
            html_parts.append("</sub>" if is_close else "<sub>")
        elif tag == "i":
            html_parts.append("</em>" if is_close else "<em>")
        elif tag in ("g", "h", "l"):
            html_parts.append("</sup>" if is_close else "<sup>")

    if pos < len(xml_str):
        tail = xml_str[pos:]
        if tail and not in_head:
            html_parts.append(html.escape(tail, quote=False))

    return " / ".join(phonetics), post_clean_html("".join(html_parts))


def extract_zh_pinyin(def_html: str) -> tuple[str, str]:
    m = re.match(r"^<p>([^<]+?)<br>(.*)$", def_html, flags=re.DOTALL)
    if not m:
        return "", def_html
    candidate = html.unescape(m.group(1)).strip()
    if len(candidate) <= 45 and PINYIN_LINE_RE.match(candidate):
        return candidate, f"<p>{m.group(2)}"
    return "", def_html


def extract_dictionary(
    ld2_path: Path, dict_source: str, category: str
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[dict[str, Any]]]:
    words_idx, words_buf, xml_buf, entry_count = unpack_ld2_streams(ld2_path)
    sample_step = max(1, entry_count // 300)
    word_samples: list[bytes] = []
    xml_samples: list[bytes] = []
    for k in range(0, entry_count, sample_step):
        w0, x0, _, rn = struct.unpack_from("<IIBB", words_idx, k * 10)
        w1, x1, _, _ = struct.unpack_from("<IIBB", words_idx, (k + 1) * 10)
        wb = words_buf[w0 + 4 * rn : w1]
        xb = xml_buf[x0:x1]
        if wb:
            word_samples.append(wb)
        if xb:
            xml_samples.append(xb)
    word_enc = detect_best_encoding(word_samples)
    xml_enc = detect_best_encoding(xml_samples)

    raw_words: list[str] = []
    raw_refs: list[tuple[int, ...]] = []
    raw_xmls: list[str] = []
    for k in range(entry_count):
        w0, x0, _, rn = struct.unpack_from("<IIBB", words_idx, k * 10)
        w1, x1, _, _ = struct.unpack_from("<IIBB", words_idx, (k + 1) * 10)
        refs = struct.unpack_from(f"<{rn}I", words_buf, w0) if rn else ()
        w = CTRL_CHAR_RE.sub("", words_buf[w0 + 4 * rn : w1].decode(word_enc, errors="replace")).strip()
        x = xml_buf[x0:x1].decode(xml_enc, errors="replace").strip() if x1 > x0 else ""
        raw_words.append(w)
        raw_refs.append(refs)
        raw_xmls.append(x)

    entries: list[dict[str, str]] = []
    char_metas: list[dict[str, Any]] = []
    strokes: list[dict[str, Any]] = []

    is_stroke_dict = ld2_path.name == "Chinese Character Stroke Index.ld2"
    is_intl_dict = ld2_path.name == "International Standard Chinese characters Dictionary.ld2"

    for idx in range(entry_count):
        dw = raw_words[idx]
        if not dw or PLACEHOLDER_Q_RE.match(dw):
            continue
        x = raw_xmls[idx]

        if is_stroke_dict and STROKE_WORD_RE.match(dw):
            targets = STROKE_TARGET_RE.findall(x)
            for ch in targets:
                ch_clean = ch.strip()
                if len(ch_clean) == 1:
                    strokes.append({"stroke_seq": dw, "char": ch_clean, "stroke_count": len(dw)})
            if targets:
                joined = "、".join(f"<a>{html.escape(t.strip(), quote=False)}</a>" for t in targets if t.strip())
                entries.append({
                    "word": dw,
                    "pinyin": f"{len(dw)}画",
                    "dict_source": dict_source,
                    "category": category,
                    "definition": f"<p>五笔画顺序 <b>{dw}</b>（{len(dw)}画）：{joined}</p>",
                })
            continue

        if not x:
            target_word = ""
            for ridx in raw_refs[idx][:2]:
                if 0 <= ridx < entry_count and ridx != idx:
                    tw = raw_words[ridx]
                    if tw and not PLACEHOLDER_Q_RE.match(tw):
                        target_word = tw
                        break
            if not target_word:
                continue
            entries.append({
                "word": dw,
                "pinyin": "",
                "dict_source": dict_source,
                "category": category,
                "definition": f'<div class="r">参见 <a>{html.escape(target_word, quote=False)}</a></div>',
            })
            continue

        if is_intl_dict and len(dw) == 1:
            py_m = PINYIN_M_RE.findall(x)
            zy_m = ZHUYIN_M_RE.findall(x)
            zm = META_ZHENGMA_RE.search(x)
            um = META_UNICODE_RE.search(x)
            gm = META_GBK_RE.search(x)
            sm = META_STROKES_RE.search(x)
            rm = META_RADICAL_RE.search(x)
            om = META_ORDER_RE.search(x)
            stroke_seq = om.group(1) if om else ""
            stroke_count = int(sm.group(1)) if sm else (len(stroke_seq) if stroke_seq else 0)
            char_metas.append({
                "char": dw,
                "pinyin": " / ".join(dict.fromkeys(p.strip() for p in py_m if p.strip())),
                "zhuyin": " / ".join(dict.fromkeys(z.strip() for z in zy_m if z.strip())),
                "strokes": stroke_count,
                "radical": rm.group(1).strip() if rm else "",
                "stroke_seq": stroke_seq,
                "unicode_hex": um.group(1).upper() if um else "",
                "gbk_hex": gm.group(1).upper() if gm else "",
                "zhengma": zm.group(1).upper() if zm else "",
            })
            if stroke_seq:
                strokes.append({"stroke_seq": stroke_seq, "char": dw, "stroke_count": len(stroke_seq)})

        ph, def_html = clean_ld2_xml(x)
        if not def_html:
            continue
        pinyin, def_html = extract_zh_pinyin(def_html)
        if not pinyin and ph:
            pinyin = ph

        entries.append({
            "word": dw,
            "pinyin": pinyin,
            "dict_source": dict_source,
            "category": category,
            "definition": def_html,
        })

    return entries, char_metas, strokes


def write_jsonl_gz(path: Path, rows: list[dict[str, Any]]) -> None:
    with gzip.open(path, "wt", encoding="utf-8", compresslevel=7) as gz:
        for row in rows:
            gz.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build sharded Chinese dictionary seeds.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--dict-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args()

    cfg = load_config(args.config)
    dict_dir = args.dict_dir or Path(cfg.get("dict_dir", "D:/antigravity/MyDict/Dict"))
    out_dir = args.out_dir or (PROJECT_ROOT / cfg.get("output_dir", "data"))
    shard_max_rows = int(cfg.get("shard_max_rows") or 210000)

    enabled = [d for d in cfg.get("dictionaries", []) if d.get("enabled", True)]
    enabled.sort(key=lambda d: d.get("priority", 100))

    all_entries: list[dict[str, str]] = []
    all_metas: list[dict[str, Any]] = []
    stroke_dedup: set[tuple[str, str]] = set()
    all_strokes: list[dict[str, Any]] = []

    for item in enabled:
        ld2_path = dict_dir / item["filename"]
        if not ld2_path.exists():
            print(f"[SKIP] Missing: {ld2_path}")
            continue
        t0 = time.perf_counter()
        entries, metas, strokes = extract_dictionary(ld2_path, item["source_name"], item["category"])
        all_entries.extend(entries)
        all_metas.extend(metas)
        for st in strokes:
            key = (st["stroke_seq"], st["char"])
            if key not in stroke_dedup:
                stroke_dedup.add(key)
                all_strokes.append(st)
        print(
            f"[OK] {item['source_name']:<12s} ({item['category']:<9s}) | "
            f"rows={len(entries):>7,} | {time.perf_counter() - t0:.2f}s"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    for old_shard in out_dir.glob("zh_seed*.jsonl.gz"):
        old_shard.unlink()

    shard_files: list[Path] = []
    for shard_idx, start in enumerate(range(0, len(all_entries), shard_max_rows), start=1):
        shard_path = out_dir / f"zh_seed_{shard_idx:02d}.jsonl.gz"
        write_jsonl_gz(shard_path, all_entries[start : start + shard_max_rows])
        shard_files.append(shard_path)

    meta_path = out_dir / "char_meta_seed.jsonl.gz"
    stroke_path = out_dir / "stroke_seed.jsonl.gz"
    write_jsonl_gz(meta_path, all_metas)
    write_jsonl_gz(stroke_path, all_strokes)

    total_gz_mb = (
        sum(p.stat().st_size for p in shard_files) + meta_path.stat().st_size + stroke_path.stat().st_size
    ) / (1024 * 1024)
    print("\n=== SUMMARY ===")
    print(f"Total entries: {len(all_entries):,} across {len(shard_files)} shards")
    print(f"Char metas: {len(all_metas):,} | Stroke index pairs: {len(all_strokes):,}")
    for p in [*shard_files, meta_path, stroke_path]:
        print(f"  - {p.name}: {p.stat().st_size / (1024 * 1024):.2f} MB")
    print(f"Combined compressed seed size: {total_gz_mb:.2f} MB")


if __name__ == "__main__":
    main()
