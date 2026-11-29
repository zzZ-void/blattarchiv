"""Seitenerkennung und Zuschneiden: ein Foto kann eine oder mehrere Seiten enthalten."""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image

import config
import ocr


def imread_unicode(path) -> np.ndarray:
    """cv2.imread scheitert auf Windows bei Umlauten im Pfad – daher bytes lesen."""
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Bild konnte nicht gelesen werden: {path}")
    return image


def imwrite_unicode(path, image: np.ndarray) -> None:
    ok, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    if not ok:
        raise ValueError(f"Bild konnte nicht geschrieben werden: {path}")
    buffer.tofile(str(path))


def _order_points(points: np.ndarray) -> np.ndarray:
    points = np.asarray(points, dtype=np.float32).reshape(4, 2)
    sums = points.sum(axis=1)
    diffs = np.diff(points, axis=1).ravel()
    return np.array([
        points[np.argmin(sums)],   # oben links
        points[np.argmin(diffs)],  # oben rechts
        points[np.argmax(sums)],   # unten rechts
        points[np.argmax(diffs)],  # unten links
    ], dtype=np.float32)


def _largest_contour(mask: np.ndarray):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    return max(contours, key=cv2.contourArea)


def detect_quads(bgr: np.ndarray) -> list[np.ndarray]:
    """Findet helle Seiten auf dunklem Untergrund (auch mehrere pro Foto)."""
    height, width = bgr.shape[:2]
    scale = min(1.0, config.MAX_DETECT_SIDE / max(height, width))
    small = cv2.resize(bgr, (max(1, int(width * scale)), max(1, int(height * scale))))
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    threshold, otsu = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    h, w = gray.shape

    best_candidates: list[tuple[float, np.ndarray]] = []
    best_coverage = 0.0
    # Helles Papier auf dunklem Grund und dunkle Schrift auf hellem Papier
    # werden beide geprüft; die Variante mit der größeren Blattfläche gewinnt.
    for polarity in (otsu, 255 - otsu):
        mask = cv2.morphologyEx(polarity, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        candidates: list[tuple[float, np.ndarray]] = []
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:10]:
            fraction = cv2.contourArea(contour) / float(w * h)
            # Fast das ganze Bild ist kein zugeschnittenes Blatt, sondern der Roh-Frame.
            if fraction < 0.10 or fraction > 0.98:
                continue
            x, y, cw, ch = cv2.boundingRect(contour)
            if float(np.mean(gray[y:y + ch, x:x + cw])) < 120:
                continue
            perimeter = cv2.arcLength(contour, True)
            quad = None
            for epsilon in np.arange(0.015, 0.061, 0.01):
                approx = cv2.approxPolyDP(contour, float(epsilon * perimeter), True)
                if len(approx) == 4:
                    quad = _order_points(approx.reshape(4, 2))
                    break
            if quad is None:
                quad = _order_points(cv2.boxPoints(cv2.minAreaRect(contour)))
            edge_w = min(np.linalg.norm(quad[1] - quad[0]), np.linalg.norm(quad[2] - quad[3]))
            edge_h = min(np.linalg.norm(quad[3] - quad[0]), np.linalg.norm(quad[2] - quad[1]))
            if edge_w < 0.12 * w or edge_h < 0.12 * h:
                continue
            if max(edge_w, edge_h) / max(1e-3, min(edge_w, edge_h)) > 2.6:
                continue
            candidates.append((fraction, quad / scale))
        coverage = sum(fraction for fraction, _ in candidates)
        if coverage > best_coverage:
            best_coverage, best_candidates = coverage, candidates

    candidates = best_candidates
    quads: list[np.ndarray] = []
    for _, quad in sorted(candidates, key=lambda item: item[0], reverse=True):
        center = quad.mean(axis=0)
        if any(np.linalg.norm(center - kept.mean(axis=0)) < 30 for kept in quads):
            continue
        # Ein schmaler Rand wird entfernt, damit kein dunkler Saum stehen bleibt.
        quad = center + (quad - center) * 0.995
        quads.append(np.clip(quad, [0, 0], [width - 1, height - 1]))
        if len(quads) >= 4:
            break

    if not quads:
        # Scan ohne sichtbaren Rand: ganzes Bild mit kleinem Sicherheitsabstand.
        pad_x, pad_y = width * 0.005, height * 0.005
        quads.append(np.array([
            [pad_x, pad_y], [width - pad_x, pad_y],
            [width - pad_x, height - pad_y], [pad_x, height - pad_y],
        ], dtype=np.float32))
    return quads


def warp_page(bgr: np.ndarray, quad: np.ndarray) -> np.ndarray:
    quad = np.asarray(quad, dtype=np.float32).reshape(4, 2)
    width = int(max(np.linalg.norm(quad[1] - quad[0]), np.linalg.norm(quad[2] - quad[3])))
    height = int(max(np.linalg.norm(quad[3] - quad[0]), np.linalg.norm(quad[2] - quad[1])))
    if width < 50 or height < 50:
        raise ValueError("Seite zu klein")
    target = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
                      dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(quad, target)
    page = cv2.warpPerspective(bgr, matrix, (width, height), borderValue=(255, 255, 255))
    scale = min(1.0, config.MAX_PAGE_SIDE / max(width, height))
    if scale < 1.0:
        page = cv2.resize(page, (int(width * scale), int(height * scale)))
    return page


def _rotate(image: np.ndarray, angle: float, border) -> np.ndarray:
    h, w = image.shape[:2]
    center = (w / 2, h / 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    new_w = int(h * sin + w * cos)
    new_h = int(h * cos + w * sin)
    matrix[0, 2] += new_w / 2 - center[0]
    matrix[1, 2] += new_h / 2 - center[1]
    return cv2.warpAffine(image, matrix, (new_w, new_h), flags=cv2.INTER_CUBIC, borderValue=border)


def deskew(page: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(page, cv2.COLOR_BGR2GRAY)
    ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    small = cv2.resize(ink, None, fx=0.4, fy=0.4, interpolation=cv2.INTER_AREA)

    def score(image: np.ndarray) -> float:
        projection = np.count_nonzero(image, axis=1).astype(np.float64)
        return float(np.var(projection))

    baseline = score(small)
    best_angle, best_score = 0.0, baseline
    for angle in np.arange(-5.0, 5.01, 0.5):
        if angle == 0:
            continue
        rotated = _rotate(small, float(angle), 0)
        value = score(rotated)
        if value > best_score:
            best_angle, best_score = float(angle), value
    if abs(best_angle) < 1.0 or best_score < baseline * 1.25:
        return page
    return _rotate(page, best_angle, (255, 255, 255))


def split_spread(page: np.ndarray) -> list[np.ndarray]:
    """Erkennt einen aufgeschlagenen Buch-Doppelversatz an der dunklen Bundlinie."""
    h, w = page.shape[:2]
    if w / max(1, h) < 1.45 or w < 600:
        return [page]
    gray = cv2.cvtColor(page, cv2.COLOR_BGR2GRAY)
    band = gray[int(h * 0.15):int(h * 0.85)]
    darkness = 255 - band.mean(axis=0)
    start, end = int(w * 0.35), int(w * 0.65)
    center = darkness[start:end]
    if center.size == 0:
        return [page]
    valley_pos = int(np.argmin(center)) + start
    valley = darkness[valley_pos]
    median = float(np.median(darkness[start:end]))
    dark_columns = int(np.count_nonzero(darkness[start:end] > max(30, median * 3)))
    if valley < max(30, median * 4) or median > 45 or dark_columns > 0.18 * (end - start):
        return [page]
    left = page[:, :valley]
    right = page[:, valley:]
    if left.shape[1] < 200 or right.shape[1] < 200:
        return [page]
    return [left, right]


def to_pil(bgr: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def crop_pages(path) -> list[Image.Image]:
    bgr = imread_unicode(path)
    quads = detect_quads(bgr)
    pages: list[np.ndarray] = []
    if quads:
        for quad in quads:
            try:
                page = warp_page(bgr, quad)
                upright = ocr.correct_orientation(to_pil(page))
                page = imread_from_pil(upright)
                page = deskew(page)
                pages.extend(split_spread(page))
            except Exception:
                continue
    if not pages:
        pad = int(min(bgr.shape[:2]) * 0.01)
        pages.append(bgr[pad:-pad, pad:-pad])
        pages = [imread_from_pil(ocr.correct_orientation(to_pil(page))) for page in pages]
    return [to_pil(page) for page in pages if page.shape[0] > 100 and page.shape[1] > 100]


def imread_from_pil(image: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR)
