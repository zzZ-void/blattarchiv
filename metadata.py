"""Metadaten aus OCR-Text: Fach, Titel, Seitenzahl, Schlagwörter."""
from __future__ import annotations

import re
from collections import Counter

import config


def normalize(text: str) -> str:
    text = (text or "").lower()
    text = (text.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
                .replace("ß", "ss"))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


STOPWORDS = set(normalize("""
der die das den dem des ein eine einen einem einer eines und oder aber auch ist sind war waren
werden wurde wurden wird sein seine ihre ihrem ihren von vom zu zum zur mit für auf im in am an
als wie dass da dann wenn noch nur auch schon sehr mehr alles etwas nicht kein keine man
ich du er sie es wir ihr sie mich dich uns euch sich mein dein sein unser euer hier dort
über unter durch bei nach vor bis seit aus bei um ohne ums ganz ganzes etwas viele wenig
seite seiten blatt blätter aufgabe aufgaben name datum klasse schule datum:
the a an of to in is and or for with on at as by from it this that be are was were
""").split())

HEADING_HINTS = (
    "arbeitsblatt", "blatt", "test", "klausur", "notizen", "zusammenfassung",
    "kapitel", "thema", "protokoll", "versuch", "gedicht", "textanalyse",
    "uebung", "überblick", "merkblatt", "loesung", "lösung", "übersicht",
)
BAD_STARTS = (
    "seite", "s.", "name", "datum", "klasse", "schule", "aufgabe", "teil",
    "1)", "2)", "a)", "b)", " punkt", "nummer", "datum:", "bearbeitet",
)


def clean_line(text: str) -> str:
    text = re.sub(r"^\s*(?:[0-9]{1,2}[\).:]?|[a-d][\)])\s*", "", (text or "").strip())
    return re.sub(r"\s+", " ", text).strip(" .:;|-")


def guess_page_number(text: str) -> int | None:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    labelled = [
        r"\bseite\s*(\d{1,3})\b", r"\bs\.?\s*(\d{1,3})\b",
        r"\bblatt\s*(?:nr\.?\s*)?(\d{1,3})\b", r"\bpage\s*(\d{1,3})\b",
    ]
    for line in lines[:8] + lines[-5:]:
        for pattern in labelled:
            match = re.search(pattern, line, flags=re.I)
            if match:
                value = int(match.group(1))
                if 1 <= value <= 999:
                    return value
    for line in [lines[0] if lines else "", lines[-1] if lines else ""]:
        match = re.fullmatch(r"\s*(\d{1,3})\s*", line)
        if match and 1 <= int(match.group(1)) <= 999:
            return int(match.group(1))
    return None


def _finish_title(title: str) -> str:
    title = re.sub(r"\s+", " ", title).strip(" .:;|-")
    if len(title) > 90:
        title = title[:87].rstrip() + "…"
    return title


def make_title(lines: list[dict], text: str, subject: str,
               page_number: int | None, index: int) -> str:
    """Nimmt den Titel aus dem oberen Seitenbereich, nicht aus dem Fließtext."""
    ordered = sorted(lines, key=lambda line: (int(line["top"]), int(line["left"])))
    good: list[tuple[dict, str, str, float]] = []
    if ordered:
        page_height = max(int(line["top"]) + int(line["height"]) for line in ordered)
        for line in ordered:
            value = clean_line(line["text"])
            lower = value.lower()
            if len(value) < 4 or len(value) > 110:
                continue
            if int(line.get("confidence", 100)) < 35:
                continue
            letters = sum(char.isalpha() for char in value)
            if letters < 0.55 * max(1, len(value.replace(" ", ""))):
                continue
            if re.fullmatch(r"[\d\W]+", value):
                continue
            if lower.startswith(BAD_STARTS) and not any(h in lower for h in HEADING_HINTS):
                continue
            top_ratio = int(line["top"]) / max(1, page_height)
            good.append((line, value, lower, top_ratio))

    top = [item for item in good if item[3] < 0.33][:8]

    # Explizite Überschriften wie „Arbeitsblatt: …“ oder „Thema: …“ bevorzugen.
    for line, value, lower, _ in top:
        if any(hint in lower for hint in HEADING_HINTS):
            title = re.sub(r"^(thema|titel|überschrift|übersicht)\s*:\s*", "", value,
                           flags=re.I).strip()
            if len(title) < 40:
                for other, other_value, other_lower, _ in top:
                    if other is line or len(title) + len(other_value) > 85:
                        continue
                    if other_lower.startswith(BAD_STARTS):
                        continue
                    if abs(int(other["left"]) - int(line["left"])) > 90:
                        continue
                    if 0 <= int(other["top"]) - int(line["top"]) <= 55:
                        title += " " + other_value
                        break
            return _finish_title(title)

    if top:
        line, value, _, _ = top[0]
        title = value
        if len(title) < 50:
            for other, other_value, other_lower, _ in top[1:3]:
                if other_lower.startswith(BAD_STARTS):
                    continue
                if abs(int(other["left"]) - int(line["left"])) > 90:
                    continue
                if 0 <= int(other["top"]) - int(line["top"]) <= 60:
                    title += " " + other_value
                    break
        words = title.split()
        if len(words) > 11:
            title = " ".join(words[:11]) + "…"
        return _finish_title(title)

    for raw in (text or "").splitlines()[:4]:
        value = clean_line(raw)
        if len(value) >= 5 and not value.lower().startswith(BAD_STARTS):
            return _finish_title(" ".join(value.split()[:9]))
    label = "Seite" if page_number else "Blatt"
    return f"{subject} – {label} {page_number or index + 1}"


def extract_keywords(text: str, title: str, limit: int = 10) -> list[str]:
    tokens = re.findall(r"[A-Za-zÄÖÜäöüß]{4,}", (text or "") + " " + (title or ""))
    counts: Counter[str] = Counter()
    title_words = {t.lower() for t in re.findall(r"[A-Za-zÄÖÜäöüß]{4,}", title or "")}
    for token in tokens:
        lower = token.lower()
        if lower in STOPWORDS or normalize(lower) in STOPWORDS:
            continue
        weight = counts[lower] + 1
        if lower in title_words:
            weight += 3
        if len(lower) > 8:
            weight += 1
        counts[lower] = min(weight, 12)
    return [word for word, _ in counts.most_common(limit)]


def subject_scores(text: str, title: str, subjects: list[dict],
                   semantic_vector=None, subject_vectors: dict | None = None,
                   feedback_centroids: dict | None = None) -> dict[str, float]:
    """Bewertet Fächer per Schlagworttreffern plus lokaler Sprachähnlichkeit."""
    body = normalize(text)
    heading = normalize(title)
    haystack = f"{heading} {body}"
    scores: dict[str, float] = {}

    for subject in subjects:
        name = subject["name"]
        keywords = {word for word in normalize(subject.get("keywords", "")).split() if len(word) > 2}
        title_hits = sum(1 for word in keywords if re.search(rf"\b{re.escape(word)}", heading))
        body_hits = sum(1 for word in keywords if re.search(rf"\b{re.escape(word)}", body))
        score = 2.0 * min(title_hits, 4) + 0.8 * min(body_hits, 6)

        if semantic_vector is not None:
            vector = subject_vectors.get(name) if subject_vectors else None
            if vector is not None:
                score += 3.0 * cosine(semantic_vector, vector)
            centroid = (feedback_centroids or {}).get(name)
            if centroid is not None:
                score += 4.0 * cosine(semantic_vector, centroid)
        scores[name] = score

    if haystack.strip() and max(scores.values(), default=0) < 0.8:
        return {name: 0.0 for name in scores}
    return scores


def cosine(left, right) -> float:
    try:
        import numpy as np
        a, b = np.asarray(left, dtype=np.float32), np.asarray(right, dtype=np.float32)
        denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
        if denominator <= 0:
            return 0.0
        return float(np.dot(a, b) / denominator)
    except Exception:
        return 0.0


def guess_subject(scores: dict[str, float]) -> tuple[str, float]:
    if not scores:
        return config.SUBJECT_STOP, 0.0
    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_name, best_score = ordered[0]
    second = ordered[1][1] if len(ordered) > 1 else 0.0
    if best_score <= 0.5:
        return config.SUBJECT_STOP, 0.0
    confidence = min(1.0, (best_score - second) / max(best_score, 1e-6))
    return best_name, confidence


def snippet(text: str, query: str = "", length: int = 190) -> str:
    flat = re.sub(r"\s+", " ", text or "").strip()
    if not flat:
        return "Kein Text erkannt"
    if query:
        words = [w for w in re.findall(r"\w+", normalize(query)) if len(w) > 2]
        lower = normalize(flat)
        for word in words:
            position = lower.find(word)
            if position >= 0:
                start = max(0, position - 45)
                return ("…" if start else "") + flat[start:start + length] + "…"
    return flat[:length] + ("…" if len(flat) > length else "")
