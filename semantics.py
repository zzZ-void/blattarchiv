"""Lokales Sprachmodell für semantische Suche und Fach-Erkennung (keine Cloud)."""
from __future__ import annotations

import threading

import numpy as np

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class SemanticModel:
    """Lädt das Modell erst beim ersten Bedarf und funktioniert sonst ohne Netz."""

    def __init__(self) -> None:
        self._model = None
        self._error: str | None = None
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return self._model is not None

    @property
    def error(self) -> str | None:
        return self._error

    def load(self) -> bool:
        if self._model is not None:
            return True
        with self._lock:
            if self._model is not None:
                return True
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(MODEL_NAME, device="cpu")
                self._error = None
                return True
            except Exception as exc:  # kein Modell/kein Paket -> Text-Suche bleibt nutzbar
                self._error = f"{type(exc).__name__}: {exc}"
                return False

    def encode(self, texts: list[str]) -> np.ndarray | None:
        if not self.load() or not texts:
            return None
        try:
            vectors = self._model.encode(
                texts, batch_size=16, convert_to_numpy=True, normalize_embeddings=True,
                show_progress_bar=False,
            )
            return np.asarray(vectors, dtype=np.float32)
        except Exception as exc:
            self._error = f"{type(exc).__name__}: {exc}"
            return None


model = SemanticModel()


def document_text(title: str, subject: str, text: str) -> str:
    return f"{title}. {subject}. {(text or '')[:1500]}"


def subject_vectors(subjects: list[dict]) -> dict[str, np.ndarray]:
    texts = [f"{s['name']}. {s.get('description', '')} {s.get('keywords', '')}" for s in subjects]
    vectors = model.encode(texts)
    if vectors is None:
        return {}
    return {subject["name"]: vectors[i] for i, subject in enumerate(subjects)}


def feedback_centroids(rows: list[dict]) -> dict[str, np.ndarray]:
    """Aus manuell korrigierten Fächern lernt das System lokale Schwerpunkte."""
    grouped: dict[str, list[np.ndarray]] = {}
    for row in rows:
        if not row.get("manual_subject") or row.get("embedding") is None:
            continue
        vector = np.frombuffer(row["embedding"], dtype=np.float32)
        grouped.setdefault(row["subject"], []).append(vector)
    result: dict[str, np.ndarray] = {}
    for name, vectors in grouped.items():
        mean = np.mean(np.stack(vectors), axis=0)
        norm = np.linalg.norm(mean)
        if norm > 0:
            result[name] = (mean / norm).astype(np.float32)
    return result


def blob(vector) -> bytes | None:
    if vector is None:
        return None
    return np.asarray(vector, dtype=np.float32).tobytes()
