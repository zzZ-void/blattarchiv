"""Import-Pipeline: Crop -> OCR -> Metadaten -> Einbettung -> Datenbank."""
from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from PIL import Image

import config
import crop
import metadata
import ocr
import semantics
import store


def log_error(message: str) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with config.ERROR_LOG.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now().isoformat(timespec='seconds')} {message}\n")


def save_page(image: Image.Image, prefix: str) -> tuple[str, str, int, int]:
    name = f"{prefix}_{uuid.uuid4().hex[:10]}.jpg"
    page_path = config.PAGES_DIR / name
    thumb_path = config.THUMBS_DIR / name
    image.convert("RGB").save(page_path, "JPEG", quality=92, optimize=True)
    thumb = image.copy()
    thumb.thumbnail((config.THUMB_WIDTH, config.THUMB_WIDTH * 2))
    thumb.convert("RGB").save(thumb_path, "JPEG", quality=82, optimize=True)
    # Immer URL-kompatible Schrägstriche speichern (auch unter Windows).
    return (page_path.relative_to(config.DATA_DIR).as_posix(),
            thumb_path.relative_to(config.DATA_DIR).as_posix(), image.width, image.height)


def process_files(job_id: str, file_paths: list[Path]) -> dict:
    subjects = store.list_subjects()
    use_semantics = semantics.model.load()
    subject_vectors = semantics.subject_vectors(subjects) if use_semantics else {}
    feedback = semantics.feedback_centroids(store.all_documents_with_embeddings())
    seq = store.next_seq()

    found: list[tuple[str, int, Image.Image]] = []
    store.update_job(job_id, message="Seiten werden erkannt …", total=len(file_paths))
    for path in file_paths:
        try:
            pages = crop.crop_pages(path)
            for index, image in enumerate(pages):
                found.append((path.name, index, image))
        except Exception as exc:
            log_error(f"Crop {path.name}: {exc}")

    store.update_job(job_id, total=len(found), done=0, message=f"{len(found)} Seiten gefunden")
    imported = 0
    for source_name, page_index, image in found:
        try:
            recognition = ocr.recognize(image)
            text = recognition["text"]
            lines = recognition["lines"]

            preliminary = metadata.guess_subject(
                metadata.subject_scores(text, "", subjects, None, {}, {})
            )[0]
            title = metadata.make_title(lines, text, preliminary, None, page_index)
            vector = None
            if use_semantics:
                vectors = semantics.model.encode([semantics.document_text(title, preliminary, text)])
                if vectors is not None:
                    vector = vectors[0]

            scores = metadata.subject_scores(text, title, subjects, vector, subject_vectors, feedback)
            subject, _confidence = metadata.guess_subject(scores)
            page_number = metadata.guess_page_number(text)
            keywords = metadata.extract_keywords(text, title)
            rel_page, rel_thumb, width, height = save_page(image, f"{seq:05d}")

            store.add_document({
                "source_file": source_name,
                "page_index": page_index,
                "seq": seq,
                "file_path": rel_page,
                "thumb_path": rel_thumb,
                "width": width,
                "height": height,
                "text": text,
                "title": title,
                "subject": subject,
                "keywords": keywords,
                "page_number": page_number,
                "order_key": float(page_number) if page_number else float(seq) + page_index * 0.01,
                "imported_at": datetime.now().isoformat(timespec="seconds"),
                "embedding": semantics.blob(vector),
            })
            imported += 1
            seq += 1
        except Exception as exc:
            log_error(f"Import {source_name} Seite {page_index + 1}: {exc}")
        store.update_job(
            job_id, done=imported,
            message=f"{imported}/{len(found)} Seiten verarbeitet – {source_name}",
        )

    import search
    search.invalidate()
    store.update_job(job_id, status="done", done=imported, total=len(found),
                     message=f"Fertig: {imported} Seiten importiert")
    return {"pages": len(found), "imported": imported}
