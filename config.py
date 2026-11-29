"""Zentrale Konfiguration für das lokale Blattarchiv."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PAGES_DIR = DATA_DIR / "pages"
THUMBS_DIR = DATA_DIR / "thumbs"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "archive.db"
ERROR_LOG = DATA_DIR / "errors.log"

# Erkennung läuft auf einer verkleinerten Kopie, gespeichert wird in Originalgröße.
MAX_DETECT_SIDE = 1400
MAX_PAGE_SIDE = 2600
THUMB_WIDTH = 320

# Fächer mit Suchbegriffen und einer Kurzbeschreibung für die semantische Zuordnung.
# Overrides und neue Fächer können später in der Oberfläche gepflegt werden.
SEED_SUBJECTS = [
    (
        "Deutsch",
        "deutsch sprache grammatik rechtschreibung aufsatz texte textanalyse lesen "
        "interpretation metaphor gedicht erzählung satzglieder kommunizieren literatur",
        "Texte, Gedichte, Grammatikübungen, Aufsätze und literarische Analysen.",
        "#ec4899",
    ),
    (
        "Mathe",
        "mathe mathematik rechnen rechnung bruchrechnung bruch brüche gleichung "
        "algebra geometrie funktion ableitung integral winkel dreieck kreis fläche "
        "umfang zahl addieren subtrahieren multiplizieren dividieren",
        "Arbeitsblätter und Notizen mit Zahlen, Formeln, Gleichungen, Geometrie und Rechenwegen.",
        "#6366f1",
    ),
    (
        "Mathe Förder",
        "förder förderung förderunterricht förderstunde stützunterricht mathe "
        "grundlagen übungen einfach schritt für schritt zusätzlich differenziert",
        "Fördermaterial und vereinfachte Übungen im Fach Mathematik.",
        "#818cf8",
    ),
    (
        "Englisch",
        "english englisch grammar vocab vocabulary text reading comprehension "
        "essay past present future word list speaking writing",
        "Englische Texte, Grammatik, Vokabeln und Hör-/Leseverständnis.",
        "#0ea5e9",
    ),
    (
        "Metallbau",
        "metall metallbau metallverarbeitung schweißen schweissen fräsen drehen "
        "blech werkstatt material eisen stahl konstruktion bauteil",
        "Metallverarbeitung, Werkstattblätter, Schweißen, Fräsen und Bauteile.",
        "#78716c",
    ),
    (
        "Physik",
        "physik kraft energie bewegung geschwindigkeit beschleunigung spannung "
        "strom widerstand temperatur wärme optik licht schall gesetz",
        "Physikalische Gesetze, Kraft, Energie, Elektrizität und Optik.",
        "#f59e0b",
    ),
    (
        "Physik Praktikum",
        "physik praktikum versuch experiment messprotokoll messung auswertung "
        "protokoll messwerte fehlerrechnung apparatur",
        "Praktikumsversuche, Messprotokolle und Auswertungen in Physik.",
        "#fbbf24",
    ),
    (
        "Künstliche Intelligenz und Technologie",
        "künstliche intelligenz kuestliche intelligenz ki technologie technologisch "
        "algorithmus programmierung daten modell maschinelles lernen neuronales netz "
        "robotik automatisierung sensor computer",
        "KI, Technologie, Algorithmen, Maschinelles Lernen und Automatisierung.",
        "#8b5cf6",
    ),
    (
        "Chemie",
        "chemie chemisch element atom molekül reaktion gleichung säure base "
        "lösung stoff formel periodensystem",
        "Chemische Stoffe, Reaktionsgleichungen, Elemente und Formeln.",
        "#14b8a6",
    ),
    (
        "Chemie Praktikum",
        "chemie praktikum versuch reaktion titrierung protokoll auswertung "
        "lösung substance labor gefahrstoff",
        "Praktikumsversuche, Laborprotokolle und Auswertungen in Chemie.",
        "#2dd4bf",
    ),
    (
        "Technisches Zeichnen / FPA",
        "technisches zeichnen fpa zeichnung bemaßung massstab maßstab normung "
        "skizze cad konstruktion projektion ansicht schnitt technik",
        "Technische Zeichnungen, FPA-Blätter, Bemaßung, Normung und Konstruktion.",
        "#0284c7",
    ),
    (
        "Geschichte",
        "geschichte historisch jahrhundert krieg revolution kaiserreich "
        "weimar bundesrepublik epoche quelle chronologie",
        "Historische Epochen, Ereignisse, Quellenarbeit und Zeitstrahlen.",
        "#a16207",
    ),
]

SUBJECT_STOP = "Unsortiert"
