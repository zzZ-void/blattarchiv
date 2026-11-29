"""End-to-End-Test mit den synthetischen Bildern; räumt danach auf."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ocr
import pipeline
import search
import store
from PIL import Image

samples = Path(__file__).resolve().parent / "samples"
store.init()
for old in store.list_documents(limit=10000):
    store.delete_document(old["id"])
if not ocr.configure():
    raise SystemExit("Tesseract nicht gefunden")

print("Tesseract OK")
job = store.create_job(len(list(samples.glob("*.jpg"))))
result = pipeline.process_files(job, sorted(samples.glob("*.jpg")))
print("Pipeline:", result)

documents = store.list_documents()
print("Dokumente:", len(documents))
for doc in documents:
    print(f"  [{doc['id']}] {doc['subject']:12} | {doc['title'][:60]:60} | "
          f"Seite {doc['page_number']} | {doc['source_file']} | {len(doc['text'])} Zeichen")

for query in ["Bruchrechnungen", "Zeig mir Mathe-Blätter zu Bruchrechnungen",
              "Schweißen Blech", "Zeig mir Deutsch Gedicht", "Seite 13"]:
    answer = search.search(query)
    print(f"\nSuche '{query}': {answer['answer']}")
    for hit in answer["results"][:3]:
        print(f"  - {hit['title'][:55]} ({hit['subject']}, {hit['score']})")

print("\nStats:", store.stats())
for doc in documents:
    store.delete_document(doc["id"])
print("Testdaten entfernt:", store.stats()["total"], "Dokumente übrig")
