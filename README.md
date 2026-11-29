# Blattarchiv

Lokales Offline-Tool für Schulblätter und Dokumentseiten: Bilder hochladen, Seiten
erkennen und zuschneiden, Text lesen, Fach/Titel/Reihenfolge bestimmen, durchsuchen.

## Start

1. Abhängigkeiten sind bereits in `.venv` installiert. Neu installieren mit:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Tesseract mit deutschen Sprachdateien ist über Scoop installiert
   (`scoop install tesseract`, Dateien `deu.traineddata`, `eng.traineddata` und
   `osd.traineddata` in `~/scoop/apps/tesseract/current/tessdata`).

3. Starten:

   ```powershell
   .\start.bat
   ```

   Der Browser öffnet automatisch `http://127.0.0.1:5000`. Der Server läuft nur auf
   localhost; die Daten verlassen den Rechner nicht.

Beim ersten Start lädt das lokale Sprachmodell
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` einmalig herunter
(ca. 470 MB, in `~/.cache/huggingface`). Danach funktioniert alles offline.

## Was es macht

- **Zuschneiden und Rotation:** Erkennt Seitenvierecke auch auf Fotos mit Hintergrund,
  begradigt perspektivische Verzerrung, korrigiert 90°/180°/270°-Drehungen per
  Tesseract-OSD und richtet leichte Schräglagen auf. Ein Foto mit einem aufgeschlagenen
  Buch wird in zwei Seiten getrennt.
- **OCR:** Tesseract liest Deutsch und Englisch. Pro Seite werden Text, Zeilenpositionen
  und daraus ein Titel abgeleitet.
- **Ordnung:** Fach wird aus Schlagwörtern **plus** lokaler Sprachähnlichkeit bestimmt.
  Seitenzahlen aus dem Text (`Seite 3`, `Blatt 2`) steuern die Reihenfolge; sonst
  gilt die Importreihenfolge. Korrekturen in der Oberfläche werden als Lernbeispiele
  für künftige Importe genutzt.
- **Suche:** Stichwortsuche (SQLite FTS5 + BM25, inklusive Umlaut-Normalisierung) und
  semantische Suche mit lokalem mehrsprachigem Modell. Modus „Auto“ mischt beides.
  Anfragen wie „Zeig mir Mathe-Blätter zu Bruchrechnungen“ werden zerlegt
  (Fach, Seitenzahl, Begriffe).
- **Korrektur:** Titel, Fach, Seitenzahl, Notizen und erkannter Text sind editierbar;
  Änderungen werden sofort neu indexiert.

## Fächer

Voreingestellt sind genau diese Fächer: Deutsch, Mathe, Mathe Förder, Englisch,
Metallbau, Physik, Physik Praktikum, Künstliche Intelligenz und Technologie, Chemie,
Chemie Praktikum, Technisches Zeichnen / FPA (inkl. aller FPA-Blätter) und Geschichte.
Weitere Fächer lassen sich in der Seitenleiste ergänzen.

## Grenzen

- Handschrift erkennt Tesseract nur schlecht; gedruckte Blätter funktionieren deutlich besser.
- Titel und Fach sind Heuristiken mit KI-Unterstützung, keine frei generierenden Texte.
  Bei unsicherer Zuordnung landet ein Blatt in „Allgemein“ bzw. „Unsortiert“ und kann
  per Klick korrigiert werden.
- Die Erkennung braucht pro Seite ca. 1–4 Sekunden auf einer CPU (Crop + OCR + Einbettung).

## Daten

Alles liegt unter `data/`: `archive.db` (Datenbank mit Volltextindex), `pages/`
(beschnittene Bilder), `thumbs/`, `uploads/` (Originale), `errors.log`.

## Technik

Python 3.15, Flask, OpenCV, Pillow, Tesseract, rank-bm25, sentence-transformers (CPU).
Keine externen APIs, keine Konten, kein API-Key.
