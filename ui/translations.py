"""
translations.py - Sistema di traduzioni per la GUI PAX Wallet (basato su JSON).

Le traduzioni della GUI vivono in: translations/gui/<lang>.json
Una lingua = un file JSON. Aggiungere una lingua significa creare un nuovo
file translations/gui/<codice>.json con le stesse chiavi di en.json.
"""

import json
import sys
from pathlib import Path


def _base_dir() -> Path:
    """Radice dei dati (gestisce anche il bundle PyInstaller onefile)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


_GUI_DIR = _base_dir() / "translations" / "gui"

# Ordine preferito nel selettore lingua (le altre lingue vengono aggiunte in coda)
_PREFERRED_ORDER = ["en", "it", "es", "ru"]


def _load_translations() -> dict:
    raw = {}
    if _GUI_DIR.is_dir():
        for path in sorted(_GUI_DIR.glob("*.json")):
            try:
                raw[path.stem] = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
    ordered = {k: raw[k] for k in _PREFERRED_ORDER if k in raw}
    for lang in raw:
        if lang not in ordered:
            ordered[lang] = raw[lang]
    return ordered


TRANSLATIONS = _load_translations()


def get_translation(language: str, key: str) -> str:
    """Ottiene la traduzione per una chiave."""
    table = TRANSLATIONS.get(language) or TRANSLATIONS.get("en", {})
    return table.get(key, key)


def get_available_languages() -> list:
    """Restituisce le lingue disponibili."""
    return list(TRANSLATIONS.keys())
