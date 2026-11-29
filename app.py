"""Lokale Web-Oberfläche für das Blattarchiv (Flask, nur auf localhost)."""
from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

import config
import metadata
import pipeline
import search
import semantics
import store

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 250 * 1024 * 1024


class _QuietJobPolling(logging.Filter):
    """Fortschrittsabfragen des Browsers nicht in die Konsole loggen."""
    def filter(self, record: logging.LogRecord) -> bool:
        return "/api/jobs/" not in record.getMessage()


logging.getLogger("werkzeug").addFilter(_QuietJobPolling())
ALLOWED = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
store.init()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/media/<path:filename>")
def media(filename: str):
    return send_from_directory(config.DATA_DIR, filename)


@app.route("/api/upload", methods=["POST"])
def upload():
    files = request.files.getlist("files")
    if not files:
        return jsonify({"error": "Keine Dateien erhalten"}), 400
    paths: list[Path] = []
    for upload_file in files:
        original = secure_filename(upload_file.filename or "")
        suffix = Path(original).suffix.lower()
        if suffix not in ALLOWED:
            continue
        target = config.UPLOADS_DIR / f"{uuid.uuid4().hex[:12]}_{original}"
        upload_file.save(target)
        paths.append(target)
    if not paths:
        return jsonify({"error": "Keine unterstützten Bilddateien dabei"}), 400
    job_id = store.create_job(len(paths))
    thread = threading.Thread(
        target=pipeline.process_files, args=(job_id, paths), daemon=True, name="import"
    )
    thread.start()
    return jsonify({"job": job_id, "files": len(paths)})


@app.route("/api/jobs/<job_id>")
def job_status(job_id: str):
    job = store.get_job(job_id)
    if not job:
        abort(404)
    return jsonify(job)


@app.route("/api/documents")
def documents():
    subject = request.args.get("subject")
    limit = min(int(request.args.get("limit", 500)), 2000)
    return jsonify({"documents": search.recent(limit=limit, subject=subject),
                    "stats": store.stats()})


@app.route("/api/documents/<int:doc_id>")
def document(doc_id: int):
    item = store.get_document(doc_id)
    if not item:
        abort(404)
    return jsonify(item)


@app.route("/api/documents/<int:doc_id>", methods=["POST", "PATCH"])
def update_document(doc_id: int):
    item = store.get_document(doc_id, with_embedding=True)
    if not item:
        abort(404)
    payload = request.get_json(silent=True) or {}
    fields: dict = {}
    if "title" in payload:
        fields["title"] = str(payload["title"])[:200]
        fields["manual_title"] = 1
    if "subject" in payload:
        fields["subject"] = str(payload["subject"])[:80]
        fields["manual_subject"] = 1
    if "notes" in payload:
        fields["notes"] = str(payload["notes"])[:5000]
    if "page_number" in payload:
        raw = payload["page_number"]
        fields["page_number"] = int(raw) if str(raw).isdigit() and int(raw) > 0 else None
        fields["manual_order"] = 1
        if fields["page_number"]:
            fields["order_key"] = float(fields["page_number"])
    if "order_key" in payload:
        try:
            fields["order_key"] = float(payload["order_key"])
            fields["manual_order"] = 1
        except (TypeError, ValueError):
            pass
    text_changed = "text" in payload and str(payload["text"]) != item.get("text", "")
    if text_changed:
        fields["text"] = str(payload["text"])
        fields["keywords"] = metadata.extract_keywords(fields["text"], fields.get("title", item["title"]))
        vector = semantics.model.encode([
            semantics.document_text(fields.get("title", item["title"]),
                                    fields.get("subject", item["subject"]), fields["text"])
        ])
        fields["embedding"] = semantics.blob(vector[0] if vector is not None else None)

    store.update_document(doc_id, fields)
    search.invalidate()
    return jsonify(store.get_document(doc_id))


@app.route("/api/documents/<int:doc_id>", methods=["DELETE"])
def delete_document(doc_id: int):
    if store.delete_document(doc_id) is None:
        abort(404)
    search.invalidate()
    return jsonify({"ok": True})


@app.route("/api/search", methods=["POST"])
def api_search():
    payload = request.get_json(silent=True) or {}
    query = str(payload.get("query", "")).strip()
    mode = str(payload.get("mode", "auto"))
    subject = payload.get("subject") or None
    if subject == "Alle":
        subject = None
    if not query:
        return jsonify({"answer": "Gib einen Suchbegriff oder einen Satz ein.",
                        "results": search.recent(subject=subject), "mode": mode,
                        "semantic": semantics.model.available})
    return jsonify(search.search(query, mode=mode, subject_filter=subject))


@app.route("/api/subjects")
def subjects():
    return jsonify({"subjects": store.list_subjects()})


@app.route("/api/subjects", methods=["POST"])
def add_subject():
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()
    if not name:
        return jsonify({"error": "Name fehlt"}), 400
    store.add_subject(name, str(payload.get("keywords", "")),
                      str(payload.get("description", "")), str(payload.get("color", "#64748b")))
    return jsonify({"ok": True})


@app.route("/api/stats")
def stats():
    semantics.model.load()
    return jsonify({
        **store.stats(),
        "semantic": semantics.model.available,
        "semantic_error": semantics.model.error,
        "semantic_model": semantics.MODEL_NAME,
        "ocr": "Tesseract deu+eng",
    })


if __name__ == "__main__":
    import webbrowser
    url = "http://127.0.0.1:5000"
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
