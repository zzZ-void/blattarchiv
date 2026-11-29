"""Prüft, dass Job-Polls aus dem Zugriffs-Log verschwinden."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app  # noqa: F401  (registriert den Filter)

logger = logging.getLogger("werkzeug")
poll = logging.LogRecord("werkzeug", logging.INFO, "", 0,
                         '"GET /api/jobs/abc HTTP/1.1" 200 -', (), None)
normal = logging.LogRecord("werkzeug", logging.INFO, "", 0,
                           '"GET /api/documents HTTP/1.1" 200 -', (), None)
print("Job-Poll sichtbar:", [f.filter(poll) for f in logger.filters])
print("Normale Anfrage sichtbar:", [f.filter(normal) for f in logger.filters])
