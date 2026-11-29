"""Erzeugt drei Testbilder (Schulblatt, Buchaufschlag, Textseite)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "samples"
OUT.mkdir(parents=True, exist_ok=True)
try:
    BIG = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 34)
    FONT = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 26)
except OSError:
    BIG = FONT = ImageFont.load_default()


def page(title: str, lines: list[str], page_no: str = "Seite 2") -> Image.Image:
    image = Image.new("RGB", (1100, 1500), "white")
    draw = ImageDraw.Draw(image)
    draw.text((80, 80), title, font=BIG, fill="black")
    y = 170
    for line in lines:
        draw.text((80, y), line, font=FONT, fill="black")
        y += 58
    draw.text((900, 1400), page_no, font=FONT, fill="black")
    return image


def on_background(image: Image.Image, angle: int = 3) -> Image.Image:
    rotated = image.rotate(angle, expand=True, fillcolor="white")
    background = Image.new("RGB", (rotated.width + 180, rotated.height + 180), (48, 54, 66))
    background.paste(rotated, (90, 90))
    return background


math = on_background(page("Arbeitsblatt: Bruchrechnungen", [
    "Thema: Bruchrechnung erweitern und kuerzen",
    "1) 1/2 + 1/3 = 3/6 + 2/6 = 5/6",
    "2) 3/4 - 1/8 = 6/8 - 1/8 = 5/8",
    "3) 2/5 mal 3/4 = 6/20 = 3/10",
    "Bitte alle Rechenwege vollstaendig aufschreiben.",
]))
math.save(OUT / "mathe_brueche.jpg", quality=94)

left = page("Metallbau: Schweißblatt", [
    "Werkstattblaetter fuer die Metallverarbeitung",
    "Blech mit der Schutzgasanlage schweissen.",
    "Vor dem Schweissen die Kanten entgraten.",
], "Seite 12")
right = page("Metallbau: Bemaßung", [
    "Technische Zeichnung lesen",
    "Alle Masse in Millimetern ohne Eintrag.",
    "Die Bemaßung liegt ausserhalb der Ansicht.",
], "Seite 13")
spread = Image.new("RGB", (left.width * 2 + 40, left.height), (30, 30, 30))
spread.paste(left, (0, 0))
spread.paste(right, (left.width + 40, 0))
spread.save(OUT / "metallbau_doppelversatz.jpg", quality=94)
(OUT / "bio_doppelversatz.jpg").unlink(missing_ok=True)

german = page("Deutsch: Textanalyse Gedicht", [
    "Interpretation: Der Panther von Rilke",
    "Das Gedicht beschreibt einen Panther im Zoo.",
    "Die Metaphern zeigen die Gefangenschaft des Tieres.",
], "Seite 7")
german.save(OUT / "deutsch_gedicht.jpg", quality=94)
german.rotate(90, expand=True).save(OUT / "deutsch_rotated90.jpg", quality=94)

print("Testbilder:", *[p.name for p in sorted(OUT.glob('*'))])
