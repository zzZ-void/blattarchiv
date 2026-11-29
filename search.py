"""Suche: Stichwort (BM25/FTS5) + lokale semantische Suche + Satzeingaben."""
from __future__ import annotations

import re

import numpy as np
from rank_bm25 import BM25Okapi

import metadata
import semantics
import store

_cache: dict = {"signature": None, "docs": [], "tokens": [], "vectors": []}


def tokenize(text: str) -> list[str]:
    return [
        word for word in re.findall(r"\w+", metadata.normalize(text))
        if len(word) > 2 and word not in metadata.STOPWORDS
    ]


def _load_docs() -> tuple[list[dict], list[list[str]], np.ndarray | None, dict]:
    docs = store.all_documents_with_embeddings()
    signature = (len(docs), max((d["id"] for d in docs), default=0),
                 sum(len(d["text"] or "") for d in docs))
    if _cache["signature"] == signature:
        return _cache["docs"], _cache["tokens"], _cache["vectors"], _cache["vector_ids"]

    tokens = [tokenize(f"{d['title']} {d['subject']} {d['text']}") for d in docs]
    vectors = None
    vector_ids: dict[int, np.ndarray] = {}
    available = [d for d in docs if d.get("embedding")]
    if available:
        vectors = np.stack([np.frombuffer(d["embedding"], dtype=np.float32) for d in available])
        vectors = vectors / np.maximum(1e-8, np.linalg.norm(vectors, axis=1, keepdims=True))
        for row, doc in zip(vectors, available):
            vector_ids[int(doc["id"])] = row
    _cache.update(signature=signature, docs=docs, tokens=tokens,
                  vectors=vectors, vector_ids=vector_ids)
    return docs, tokens, vectors, vector_ids


def invalidate() -> None:
    _cache["signature"] = None


def parse_query(query: str) -> dict:
    normalized = metadata.normalize(query)
    subjects = store.list_subjects()
    found_subject = None
    subject_terms: set[str] = set()
    for subject in subjects:
        words = [w for w in metadata.normalize(subject["name"]).split() if len(w) > 2]
        keywords = [w for w in metadata.normalize(subject.get("keywords", "")).split() if len(w) > 3]
        if any(re.search(rf"\b{re.escape(word)}\b", normalized) for word in words + keywords[:25]):
            found_subject = subject["name"]
            subject_terms = set(words)
            break
    page = None
    match = re.search(r"\b(?:seite|blatt|page)\s*(\d{1,3})\b", normalized, flags=re.I)
    if match:
        page = int(match.group(1))
    phrases = re.findall(r'"([^"]{3,})"', query)
    clean = re.sub(r"\b(zeig|zeige|mir|finde|suche|bitte|welche|welcher|welches|gib|brauche|"
                   r"hast|mal|den|die|das|nach|ueber|über|zu|mit)\b", " ", query, flags=re.I)
    return {"subject": found_subject, "page": page, "phrases": phrases,
            "subject_terms": subject_terms,
            "clean": re.sub(r"\s+", " ", clean).strip()}


def _term_matches(query_term: str, doc_term: str) -> bool:
    if query_term == doc_term:
        return True
    return (len(query_term) >= 4 and len(doc_term) >= 4
            and query_term[:4] == doc_term[:4])


def _normalize(scores: np.ndarray) -> np.ndarray:
    if scores.size == 0:
        return scores
    low, high = float(scores.min()), float(scores.max())
    if high - low < 1e-6:
        return np.zeros_like(scores)
    return (scores - low) / (high - low)


def search(query: str, mode: str = "auto", subject_filter: str | None = None,
           limit: int = 24) -> dict:
    docs, tokens, doc_vectors, vector_ids = _load_docs()
    if not docs:
        return {"answer": "Das Archiv ist noch leer. Lade zuerst Bilder hoch.",
                "results": [], "mode": mode, "semantic": semantics.model.available}

    parsed = parse_query(query)
    query_tokens = [term for term in tokenize(parsed["clean"] or query)
                    if term not in parsed["subject_terms"]]
    if not query_tokens:
        query_tokens = tokenize(query)
    bm25 = BM25Okapi(tokens)
    raw_lexical = np.asarray(bm25.get_scores(query_tokens), dtype=np.float32)
    lexical = _normalize(raw_lexical)

    semantic_by_id: dict[int, float] = {}
    cosine_by_id: dict[int, float] = {}
    if query.strip() and doc_vectors is not None:
        query_vector = semantics.model.encode([query])
        if query_vector is not None:
            cosine = doc_vectors @ query_vector[0]
            semantic_by_id = {doc_id: float(value) * 0.5 + 0.5
                              for doc_id, value in zip(vector_ids.keys(), cosine)}
            cosine_by_id = {doc_id: float(value) for doc_id, value in zip(vector_ids.keys(), cosine)}

    results = []
    for index, doc in enumerate(docs):
        score = float(lexical[index]) * 0.55
        if doc["id"] in semantic_by_id:
            score += semantic_by_id[doc["id"]] * 0.45
        elif mode == "semantic":
            score += float(lexical[index]) * 0.45

        boost = 0.0
        if parsed["subject"] and doc["subject"] == parsed["subject"]:
            boost += 0.30
        if parsed["page"] and doc.get("page_number") == parsed["page"]:
            boost += 0.25
        haystack = f"{doc['title']} {doc['text']}".lower()
        for phrase in parsed["phrases"]:
            if phrase.lower() in haystack:
                boost += 0.20
        score += boost

        if subject_filter and subject_filter != "Alle" and doc["subject"] != subject_filter:
            continue
        if parsed["subject"] and doc["subject"] != parsed["subject"]:
            continue
        if parsed["page"] and doc.get("page_number") != parsed["page"]:
            continue
        doc_tokens = set(tokens[index])
        has_term = any(_term_matches(qterm, dterm) for qterm in query_tokens for dterm in doc_tokens)
        if not has_term and query_tokens:
            hay = metadata.normalize(f"{doc['title']} {doc['text']}")
            has_term = any(len(qterm) > 3 and qterm in hay for qterm in query_tokens)
        cosine = cosine_by_id.get(doc["id"], 0)
        lexical_hit = float(raw_lexical[index]) > 0 and (has_term or cosine > 0.35)
        # Exakte/nahe Begriffe zählen immer; Semantik nur bei klarer Ähnlichkeit.
        evidence = has_term or lexical_hit or boost >= 0.45 or cosine > 0.60
        if query.strip() and not evidence:
            continue

        results.append((score, doc))

    results.sort(key=lambda item: item[0], reverse=True)
    hits = []
    for score, doc in results[:limit]:
        item = {key: doc[key] for key in
                ("id", "title", "subject", "page_number", "thumb_path", "source_file")}
        item["score"] = round(score, 3)
        item["snippet"] = metadata.snippet(doc["text"], parsed["clean"] or query)
        hits.append(item)

    return {
        "answer": build_answer(query, hits, parsed),
        "results": hits,
        "mode": mode,
        "semantic": semantics.model.available,
        "subject_hint": parsed["subject"],
    }


def build_answer(query: str, hits: list[dict], parsed: dict) -> str:
    if not hits:
        return ("Dazu habe ich nichts gefunden. Versuche andere Begriffe, einen anderen "
                "Fachfilter oder prüfe, ob die Blätter schon importiert sind.")
    count = len(hits)
    if count == 1:
        answer = "Ich habe 1 passendes Blatt gefunden:"
    else:
        answer = f"Ich habe {count} passende Blätter gefunden – sortiert nach Trefflichkeit:"
    details = []
    for hit in hits[:3]:
        page = f", Seite {hit['page_number']}" if hit.get("page_number") else ""
        details.append(f"„{hit['title']}“ ({hit['subject']}{page})")
    answer += " " + "; ".join(details) + "."
    if parsed["subject"]:
        answer += f" Ich habe dabei bevorzugt nach {parsed['subject']} gefiltert."
    if count > 3:
        answer += f" Weitere {count - 3} Treffer stehen darunter."
    return answer


def recent(limit: int = 24, subject: str | None = None) -> list[dict]:
    docs = store.list_documents(subject=subject, limit=limit)
    return [{
        "id": d["id"], "title": d["title"], "subject": d["subject"],
        "page_number": d["page_number"], "thumb_path": d["thumb_path"],
        "source_file": d["source_file"],
        "snippet": metadata.snippet(d["text"]),
        "score": None,
    } for d in docs]
