"""웹에서 배운 언어 표현 저장소 (용어집·번역 메모리).

- 허용 사이트 목록(sources)과 배운 표현(entries)을 SQLite 파일 하나(`DATA_DIR/lexicon/lexicon.db`)에 둔다.
- 표현은 운영자가 허용한 웹 페이지에서만 배운다. **사용자가 올린 사진·영상·번역 기록은 여기에 쓰지 않는다**
  (번역할 때는 읽기만 한다. 조회 횟수도 남기지 않는다).
- 페이지 원문은 저장하지 않는다. 표현, 번역, 짧은 예문(120자 이하), 출처 주소만 남긴다.
- 지금은 AI 서버 데이터 폴더에 있다. 글로벌 DB 가 생기면 이 모듈만 바꾼다.
"""
import re
import sqlite3
import threading
from datetime import datetime, timezone

from .config import settings

_DB_PATH = settings.data_dir / "lexicon" / "lexicon.db"
_lock = threading.Lock()
_conn: sqlite3.Connection | None = None

KINDS = ("idiom", "slang", "phrase", "term", "name")
MAX_HINTS = 30


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL UNIQUE,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_lang TEXT NOT NULL,
                target_lang TEXT NOT NULL,
                term TEXT NOT NULL,
                translation TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'phrase',
                note TEXT NOT NULL DEFAULT '',
                example TEXT NOT NULL DEFAULT '',
                url TEXT NOT NULL DEFAULT '',
                domain TEXT NOT NULL DEFAULT '',
                seen INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (source_lang, target_lang, term, translation)
            );
            CREATE INDEX IF NOT EXISTS entries_pair ON entries (source_lang, target_lang);
            """
        )
        _conn = conn
    return _conn


# ------------------------------------------------------------------ 허용 사이트
def list_sources() -> list[dict]:
    with _lock:
        rows = _db().execute("SELECT id, domain, note, created_at FROM sources ORDER BY domain").fetchall()
    return [{"id": r["id"], "domain": r["domain"], "note": r["note"], "createdAt": r["created_at"]} for r in rows]


def add_source(domain: str, note: str = "") -> dict:
    with _lock:
        db = _db()
        db.execute(
            "INSERT INTO sources (domain, note, created_at) VALUES (?, ?, ?) ON CONFLICT(domain) DO UPDATE SET note = excluded.note",
            (domain, note.strip()[:200], _now()),
        )
        db.commit()
        r = db.execute("SELECT id, domain, note, created_at FROM sources WHERE domain = ?", (domain,)).fetchone()
    return {"id": r["id"], "domain": r["domain"], "note": r["note"], "createdAt": r["created_at"]}


def remove_source(source_id: int) -> bool:
    with _lock:
        db = _db()
        cur = db.execute("DELETE FROM sources WHERE id = ?", (source_id,))
        db.commit()
    return cur.rowcount > 0


def allowed_domains() -> list[str]:
    return [s["domain"] for s in list_sources()]


# ------------------------------------------------------------------ 배운 표현
def _entry(r: sqlite3.Row) -> dict:
    return {
        "id": r["id"],
        "sourceLang": r["source_lang"],
        "targetLang": r["target_lang"],
        "term": r["term"],
        "translation": r["translation"],
        "kind": r["kind"],
        "note": r["note"],
        "example": r["example"],
        "url": r["url"],
        "domain": r["domain"],
        "seen": r["seen"],
        "createdAt": r["created_at"],
        "updatedAt": r["updated_at"],
    }


def add_entries(source_lang: str, target_lang: str, items: list[dict], url: str, domain: str) -> int:
    """새로 배운 표현 수를 돌려준다. 이미 있는 표현은 본 횟수만 올린다."""
    added = 0
    now = _now()
    with _lock:
        db = _db()
        for it in items:
            key = (source_lang, target_lang, it["term"], it["translation"])
            row = db.execute(
                "SELECT id FROM entries WHERE source_lang = ? AND target_lang = ? AND term = ? AND translation = ?", key
            ).fetchone()
            if row:
                db.execute("UPDATE entries SET seen = seen + 1, updated_at = ? WHERE id = ?", (now, row["id"]))
                continue
            db.execute(
                """INSERT INTO entries (source_lang, target_lang, term, translation, kind, note, example, url, domain, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (*key, it["kind"], it["note"], it["example"], url, domain, now, now),
            )
            added += 1
        db.commit()
    return added


def list_entries(source_lang: str | None = None, target_lang: str | None = None, q: str | None = None, limit: int = 200) -> dict:
    where, args = [], []
    if source_lang:
        where.append("source_lang = ?")
        args.append(source_lang)
    if target_lang:
        where.append("target_lang = ?")
        args.append(target_lang)
    if q:
        where.append("(term LIKE ? OR translation LIKE ? OR note LIKE ?)")
        args += [f"%{q}%"] * 3
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    with _lock:
        db = _db()
        total = db.execute(f"SELECT COUNT(*) FROM entries {clause}", args).fetchone()[0]
        rows = db.execute(f"SELECT * FROM entries {clause} ORDER BY updated_at DESC LIMIT ?", [*args, max(1, min(limit, 1000))]).fetchall()
    return {"total": total, "items": [_entry(r) for r in rows]}


def remove_entry(entry_id: int) -> bool:
    with _lock:
        db = _db()
        cur = db.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
        db.commit()
    return cur.rowcount > 0


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def lookup(texts: list[str], source_lang: str, target_lang: str, limit: int = MAX_HINTS) -> list[dict]:
    """번역할 문장들에 실제로 나오는 표현만 골라 돌려준다 (읽기 전용 — 사용자 문장은 저장하지 않음)."""
    haystack = _norm("\n".join(t for t in texts if t))
    if not haystack:
        return []
    sql = "SELECT * FROM entries WHERE target_lang = ?"
    args: list = [target_lang]
    if source_lang and source_lang != "auto":
        sql += " AND source_lang = ?"
        args.append(source_lang)
    with _lock:
        rows = _db().execute(sql, args).fetchall()
    found = [r for r in rows if len(r["term"]) >= 2 and _norm(r["term"]) in haystack]
    found.sort(key=lambda r: (-len(r["term"]), -r["seen"]))  # 긴 표현(관용구)을 먼저
    picked, seen_terms = [], set()
    for r in found:
        key = _norm(r["term"])
        if key in seen_terms:
            continue
        seen_terms.add(key)
        picked.append(_entry(r))
        if len(picked) >= limit:
            break
    return picked


def hint_text(entries: list[dict]) -> str | None:
    """번역 지시(system)에 덧붙일 참고 용어집."""
    if not entries:
        return None
    lines = [
        "Reference glossary learned from real web usage. Use these renderings when the term appears and fits the context.",
        "Do not force a glossary entry if the sentence clearly means something else.",
    ]
    for e in entries:
        note = f" ({e['note']})" if e["note"] else ""
        lines.append(f"- {e['term']} → {e['translation']}{note}")
    return "\n".join(lines)


def stats() -> dict:
    with _lock:
        db = _db()
        total = db.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        pairs = db.execute(
            "SELECT source_lang, target_lang, COUNT(*) AS n FROM entries GROUP BY source_lang, target_lang ORDER BY n DESC"
        ).fetchall()
        sources = db.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    return {
        "entries": total,
        "sources": sources,
        "pairs": [{"sourceLang": p["source_lang"], "targetLang": p["target_lang"], "count": p["n"]} for p in pairs],
    }
