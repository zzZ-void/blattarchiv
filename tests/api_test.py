"""Prüft die Flask-Routen ohne echten Server."""
import io
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as webapp
import store

client = webapp.app.test_client()
for old in store.list_documents(limit=10000):
    store.delete_document(old["id"])

for path in ["/", "/api/stats", "/api/subjects", "/api/documents"]:
    response = client.get(path)
    print(path, response.status_code)

subjects = client.get("/api/subjects").json["subjects"]
print("Fächer:", [s["name"] for s in subjects])

sample = Path(__file__).resolve().parent / "samples" / "mathe_brueche.jpg"
with sample.open("rb") as handle:
    upload = client.post(
        "/api/upload",
        data={"files": (io.BytesIO(handle.read()), "mathe_brueche.jpg")},
        content_type="multipart/form-data",
    )
print("Upload:", upload.status_code, upload.json)
job_id = upload.json["job"]
for _ in range(120):
    job = client.get(f"/api/jobs/{job_id}").json
    if job["status"] == "done":
        break
    time.sleep(0.5)
print("Job:", job["status"], job["message"])

print("Dokumente:", len(client.get("/api/documents").json["documents"]))
answer = client.post("/api/search", json={"query": "Bruchrechnungen", "mode": "auto"}).json
print("Suche:", answer["answer"])
doc_id = answer["results"][0]["id"]
print("Detail:", client.get(f"/api/documents/{doc_id}").status_code)
print("Update:", client.post(f"/api/documents/{doc_id}", json={"title": "Testtitel"}).status_code)
print("Delete:", client.delete(f"/api/documents/{doc_id}").status_code)

for doc in store.list_documents(limit=1000):
    store.delete_document(doc["id"])
print("Aufgeräumt:", store.stats()["total"])
