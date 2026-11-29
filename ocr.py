"""Offline-Texterkennung mit Tesseract (Deutsch + Englisch)."""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import pytesseract
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


_configured = False


def configure() -> bool:
    """Findet Tesseract und die deutschen Sprachdateien, auch bei Scoop-Installation."""
    global _configured
    if _configured:
        return True
    executable = shutil.which("tesseract")
    if not executable:
        candidates = sorted(Path.home().glob("scoop/apps/tesseract/*/tesseract.exe"))
        if candidates:
            executable = str(candidates[-1])
    if not executable:
        return False
    pytesseract.pytesseract.tesseract_cmd = executable

    language_files = list(Path(executable).parent.glob("tessdata/deu.traineddata"))
    language_files += list(Path.home().glob("scoop/persist/tesseract/tessdata/deu.traineddata"))
    if language_files:
        os.environ["TESSDATA_PREFIX"] = str(language_files[0].parent)
    _configured = True
    return True


def _preprocess(image: Image.Image) -> Image.Image:
    gray = ImageOps.grayscale(image)
    if gray.width < 1200:
        factor = min(2.0, 1200 / max(1, gray.width))
        gray = gray.resize((int(gray.width * factor), int(gray.height * factor)))
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = ImageEnhance.Contrast(gray).enhance(1.25)
    return gray.filter(ImageFilter.UnsharpMask(radius=1.2, percent=130, threshold=3))


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"(\w+)-\n(\w+)", r"\1\2", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _group_lines(data: dict) -> list[dict]:
    """image_to_data liefert Wörter – hier werden sie zu echten Zeilen zusammengesetzt."""
    groups: dict[tuple, dict] = {}
    for index, raw in enumerate(data.get("text", [])):
        value = (raw or "").strip()
        if not value:
            continue
        try:
            confidence = int(data.get("conf", ["-1"])[index] or -1)
        except (TypeError, ValueError):
            continue
        if confidence < 15:
            continue
        key = (int(data["block_num"][index]), int(data["par_num"][index]),
               int(data["line_num"][index]))
        group = groups.setdefault(key, {"words": [], "top": 10 ** 9, "left": 10 ** 9,
                                        "right": 0, "height": 0, "confidence": 100})
        group["words"].append(value)
        group["top"] = min(group["top"], int(data["top"][index]))
        group["left"] = min(group["left"], int(data["left"][index]))
        group["right"] = max(group["right"], int(data["left"][index]) + int(data["width"][index]))
        group["height"] = max(group["height"], int(data["height"][index]))
        group["confidence"] = min(group["confidence"], confidence)
    lines = [{
        "text": " ".join(group["words"]),
        "top": group["top"],
        "left": group["left"],
        "height": group["height"],
        "width": max(1, group["right"] - group["left"]),
        "confidence": group["confidence"],
    } for group in groups.values()]
    lines.sort(key=lambda line: (line["top"], line["left"]))
    return lines


def recognize(image: Image.Image) -> dict:
    """Gibt Fließtext und Zeilen mit Positionen zurück (für Titel-Erkennung)."""
    result = {"text": "", "lines": []}
    if not configure():
        return result
    prepared = _preprocess(image)

    def run(psm: int) -> list[dict]:
        data = pytesseract.image_to_data(
            prepared, lang="deu+eng", config=f"--psm {psm}", output_type=pytesseract.Output.DICT
        )
        return _group_lines(data)

    lines = run(3)
    text = "\n".join(line["text"] for line in lines)
    if len(text) < 25:
        alternative = run(6)
        alt = "\n".join(line["text"] for line in alternative)
        if len(alt) > len(text):
            text, lines = alt, alternative

    result["text"] = _clean_text(text)
    result["lines"] = lines
    return result


def correct_orientation(image: Image.Image) -> Image.Image:
    """Erkennt 0/90/180/270-Grad-Drehungen per Tesseract OSD und richtet das Bild auf."""
    if not configure():
        return image
    try:
        osd = pytesseract.image_to_osd(
            _preprocess(image), output_type=pytesseract.Output.DICT
        )
        angle = int(osd.get("rotate", 0)) % 360
    except Exception:
        return image
    if angle in (90, 180, 270):
        return image.rotate(-angle, expand=True, fillcolor="white")
    return image
