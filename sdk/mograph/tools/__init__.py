"""Lightweight search over sdk/TOOLS_INDEX.md so agents never load the full 186 KB index."""
from pathlib import Path
import re

SDK = Path(__file__).resolve().parents[2]
INDEX_PATH = SDK / "TOOLS_INDEX.md"


def _sections(text):
    chunks = []
    title = "Overview"
    buf = []
    for line in text.splitlines():
        if re.match(r"^#{1,4}\s+", line):
            if buf:
                chunks.append((title, "\n".join(buf)))
            title = line.lstrip("#").strip()
            buf = [line]
        else:
            buf.append(line)
    if buf:
        chunks.append((title, "\n".join(buf)))
    return chunks


def find(query, limit=5, index_path=None):
    path = Path(index_path) if index_path else INDEX_PATH
    if not path.exists():
        return []
    tokens = [t.lower() for t in re.findall(r"[\w\u0600-\u06FF]+", query) if len(t) > 1]
    if not tokens:
        return []
    scored = []
    for title, body in _sections(path.read_text(encoding="utf-8", errors="replace")):
        tl = title.lower()
        bl = body.lower()
        score = sum(3 for t in tokens if t in tl) + sum(bl.count(t) for t in tokens)
        if score > 0:
            snippet = " ".join(l.strip() for l in body.splitlines()[1:4] if l.strip())[:220]
            scored.append((score, title, snippet))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored[: max(1, min(limit, 5))]
