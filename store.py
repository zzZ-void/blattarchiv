"""SQLite-Speicher: Dokumente, Volltextindex (FTS5), Fächer und Jobs."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime

import config


SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_file TEXT NOT NULL,
    page_index INTEGER NOT NULL DEFAULT 0,
    seq INTEGER NOT NULL,
    file_path TEXT NOT NULL,
    thumb_path TEXT NOT NULL,
    width INTEGER,
    height INTEGER,
    text TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL DEFAULT 'Unsortiert',
    keywords TEXT NOT NULL DEFAULT '[]',
    page_number INTEGER,
    order_key REAL NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    manual_subject INTEGER NOT NULL DEFAULT 0,
    manual_title INTEGER NOT NULL DEFAULT 0,
    manual_order INTEGER NOT NULL DEFAULT 0,
    embedding BLOB,
    imported_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
    text, title, subject, keywords,
    content='documents', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS docs_fts_insert AFTER INSERT ON documents BEGIN
    INSERT INTO docs_fts(rowid, text, title, subject, keywords)
    VALUES (new.id, new.text, new.title, new.subject, new.keywords);
END;

CREATE TRIGGER IF NOT EXISTS docs_fts_delete AFTER DELETE ON documents BEGIN
    INSERT INTO docs_fts(docs_fts, rowid, text, title, subject, keywords)
    VALUES ('delete', old.id, old.text, old.title, old.subject, old.keywords);
END;

CREATE TRIGGER IF NOT EXISTS docs_fts_update AFTER UPDATE ON documents BEGIN
    INSERT INTO docs_fts(docs_fts, rowid, text, title, subject, keywords)
    VALUES ('delete', old.id, old.text, old.title, old.subject, old.keywords);
    INSERT INTO docs_fts(rowid, text, title, subject, keywords)
    VALUES (new.id, new.text, new.title, new.subject, new.keywords);
END;

CREATE TABLE IF NOT EXISTS subjects (
    name TEXT PRIMARY KEY,
    keywords TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    color TEXT NOT NULL DEFAULT '#64748b',
    is_default INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    total INTEGER NOT NULL DEFAULT 0,
    done INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def db():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    for directory in (config.DATA_DIR, config.PAGES_DIR, config.THUMBS_DIR, config.UPLOADS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.executescript(SCHEMA)
        names = [name for name, *_ in config.SEED_SUBJECTS]
        placeholders = ",".join("?" for _ in names)
        conn.execute(
            f"DELETE FROM subjects WHERE is_default=1 AND name NOT IN ({placeholders})", names
        )
        # Alte Windows-Pfade (Backslash) in URL-Pfade umwandeln.
        conn.execute(
            "UPDATE documents SET file_path = REPLACE(file_path, char(92), '/'), "
            "thumb_path = REPLACE(thumb_path, char(92), '/') "
            "WHERE file_path LIKE '%' || char(92) || '%' OR thumb_path LIKE '%' || char(92) || '%'"
        )
        for name, keywords, description, color in config.SEED_SUBJECTS:
            conn.execute(
                "INSERT OR IGNORE INTO subjects(name, keywords, description, color, is_default) "
                "VALUES (?, ?, ?, ?, 1)",
                (name, keywords, description, color),
            )


def public_row(row: sqlite3.Row) -> dict:
    data = {key: row[key] for key in row.keys() if key != "embedding"}
    try:
        data["keywords"] = json.loads(data.get("keywords") or "[]")
    except (ValueError, TypeError):
        data["keywords"] = []
    return data


def add_document(values: dict) -> int:
    columns = [
        "source_file", "page_index", "seq", "file_path", "thumb_path",
        "width", "height", "text", "title", "subject", "keywords",
        "page_number", "order_key", "imported_at", "embedding",
    ]
    payload = []
    for column in columns:
        value = values.get(column)
        if column == "keywords" and not isinstance(value, str):
            value = json.dumps(value or [], ensure_ascii=False)
        payload.append(value)
    with db() as conn:
        cur = conn.execute(
            f"INSERT INTO documents({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            payload,
        )
        return int(cur.lastrowid)


def get_document(doc_id: int, with_embedding: bool = False):
    with db() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    if row is None:
        return None
    return dict(row) if with_embedding else public_row(row)


def list_documents(subject: str | None = None, limit: int = 1000, offset: int = 0) -> list[dict]:
    query = "SELECT * FROM documents"
    params: list = []
    if subject and subject != "Alle":
        query += " WHERE subject=?"
        params.append(subject)
    query += " ORDER BY subject, order_key, seq, id LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    with db() as conn:
        return [public_row(r) for r in conn.execute(query, params).fetchall()]


def all_documents_with_embeddings() -> list[dict]:
    with db() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT id, title, subject, text, embedding, page_number, thumb_path, source_file "
            "FROM documents"
        ).fetchall()]


def update_document(doc_id: int, fields: dict) -> None:
    allowed = {
        "title", "subject", "notes", "order_key", "page_number",
        "manual_subject", "manual_title", "manual_order", "text", "keywords", "embedding",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    if "keywords" in updates and not isinstance(updates["keywords"], str):
        updates["keywords"] = json.dumps(updates["keywords"], ensure_ascii=False)
    assignments = ", ".join(f"{k}=?" for k in updates)
    with db() as conn:
        conn.execute(f"UPDATE documents SET {assignments} WHERE id=?", [*updates.values(), doc_id])


def delete_document(doc_id: int) -> dict | None:
    doc = get_document(doc_id)
    if doc is None:
        return None
    with db() as conn:
        conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    for key in ("file_path", "thumb_path"):
        path = config.DATA_DIR / doc[key]
        if path.exists():
            path.unlink(missing_ok=True)
    return doc


def next_seq() -> int:
    with db() as conn:
        row = conn.execute("SELECT COALESCE(MAX(seq), 0) + 1 AS n FROM documents").fetchone()
        return int(row["n"])


def fts_search(query: str, limit: int = 200) -> dict[int, float]:
    """Gibt id -> BM25-Score zurück (negativ; je höher, desto besser)."""
    terms = [t for t in query.split() if len(t) > 1]
    if not terms:
        return {}
    safe = " ".join('"' + t.replace('"', "") + '"*' for t in terms[:12])
    with db() as conn:
        try:
            rows = conn.execute(
                "SELECT rowid, bm25(docs_fts) AS score FROM docs_fts WHERE docs_fts MATCH ? "
                "ORDER BY score LIMIT ?",
                (safe, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            return {}
    return {int(r["rowid"]): float(r["score"]) for r in rows}


def list_subjects() -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT s.name, s.keywords, s.description, s.color, "
            "COUNT(d.id) AS count FROM subjects s "
            "LEFT JOIN documents d ON d.subject = s.name "
            "GROUP BY s.name ORDER BY s.name"
        ).fetchall()
    result = [dict(r) for r in rows]
    with db() as conn:
        orphan = conn.execute(
            "SELECT COUNT(*) AS n FROM documents WHERE subject=?", (config.SUBJECT_STOP,)
        ).fetchone()["n"]
    result.append({"name": config.SUBJECT_STOP, "keywords": "", "description": "",
                   "color": "#94a3b8", "count": int(orphan)})
    return result


def add_subject(name: str, keywords: str = "", description: str = "", color: str = "#64748b") -> None:
    with db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO subjects(name, keywords, description, color, is_default) "
            "VALUES (?, ?, ?, ?, 0)",
            (name.strip(), keywords.strip(), description.strip(), color),
        )


def stats() -> dict:
    with db() as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM documents").fetchone()["n"]
        subjects = conn.execute(
            "SELECT subject, COUNT(*) AS n FROM documents GROUP BY subject ORDER BY n DESC"
        ).fetchall()
        last = conn.execute("SELECT imported_at FROM documents ORDER BY id DESC LIMIT 1").fetchone()
    return {
        "total": int(total),
        "by_subject": {r["subject"]: int(r["n"]) for r in subjects},
        "last_import": last["imported_at"] if last else None,
    }


def create_job(total: int = 0) -> str:
    job_id = uuid.uuid4().hex
    with db() as conn:
        conn.execute(
            "INSERT INTO jobs(id, status, total, done, message, created_at) VALUES (?, ?, ?, 0, ?, ?)",
            (job_id, "running", total, "Import gestartet", now()),
        )
    return job_id


def update_job(job_id: str, **fields) -> None:
    allowed = {"status", "total", "done", "message"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    assignments = ", ".join(f"{k}=?" for k in updates)
    with db() as conn:
        conn.execute(f"UPDATE jobs SET {assignments} WHERE id=?", [*updates.values(), job_id])


def get_job(job_id: str) -> dict | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return dict(row) if row else None
