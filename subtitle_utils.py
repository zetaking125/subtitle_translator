from __future__ import annotations

import os
import re
import shutil


CUE_RE = re.compile(
    r"(\d+)\s*\n\s*(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*\n(.*?)(?=\n\s*\n|\Z)",
    re.DOTALL,
)


def parse_srt(text: str):
    cues = []
    for m in CUE_RE.finditer(text):
        idx = m.group(1)
        start = m.group(2).replace(".", ",")
        end = m.group(3).replace(".", ",")
        body = m.group(4).strip("\n")
        cues.append({"index": idx, "start": start, "end": end, "text": body})
    return cues


def cues_to_text(cues):
    return "\n\n".join(c["text"] for c in cues)


def text_to_cues(cues, translated_blocks):
    # translated_blocks: list of strings aligned with cues
    for c, t in zip(cues, translated_blocks):
        c["text"] = t.strip()
    return cues


def write_srt(cues, path):
    with open(path, "w", encoding="utf-8") as f:
        for c in cues:
            f.write(f"{c['index']}\n{c['start']} --> {c['end']}\n{c['text']}\n\n")


def split_chunks_by_cue(cues, max_chars=3000):
    chunks = []
    cur = []
    cur_len = 0
    for c in cues:
        t = c["text"]
        if cur and cur_len + len(t) > max_chars:
            chunks.append(cur)
            cur = []
            cur_len = 0
        cur.append(c)
        cur_len += len(t)
    if cur:
        chunks.append(cur)
    return chunks


def translate_file(src_path, out_path, engine, source, target, progress_callback=None):
    with open(src_path, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    cues = parse_srt(text)
    if not cues:
        # fallback: just translate whole text
        translated = engine.translate(text, progress_callback=progress_callback)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(translated)
        return

    # translate cue texts in batches to keep timing intact
    texts = [c["text"] for c in cues]
    # build a numbered block preserving cue boundaries
    joined = "\n\n".join(f"[[{i}]]\n{t}" for i, t in enumerate(texts))

    def cb(cur, total):
        if progress_callback:
            progress_callback(cur, total)

    translated = engine.translate(joined, progress_callback=cb)

    # parse back
    # try to split by markers
    parts = re.split(r"\[\[(\d+)\]\]", translated)
    # parts: ['', '0', 'text', '1', 'text', ...]
    result_map = {}
    i = 1
    while i + 1 < len(parts):
        try:
            idx = int(parts[i])
        except ValueError:
            i += 2
            continue
        result_map[idx] = parts[i + 1].strip()
        i += 2

    for idx, c in enumerate(cues):
        if idx in result_map and result_map[idx]:
            c["text"] = result_map[idx]

    write_srt(cues, out_path)


def copy_original(src_path, out_path):
    shutil.copyfile(src_path, out_path)
