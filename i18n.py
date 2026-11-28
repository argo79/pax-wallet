#!/usr/bin/env python3
"""i18n.py — Sistema di traduzioni a chiavi con file JSON espandibili.

Uso:
    from i18n import N_
    t = N_("it")          # oppure N_() per auto-rilevamento
    t("menu.wallet")      # -> stringa tradotta
    t("unlock.wrong_password", remaining=3)  # -> formattazione

I file di traduzione sono in `locale/<lang>.json` (JSON annidato per sezione).
Aggiungere una lingua = aggiungere `locale/<lang>.json` con le stesse chiavi.
"""
import json
import locale as _locale
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
_LOCALE_DIR = _BASE_DIR / "translations"
_DEFAULT_LANG = "it"

_cache: Dict[str, Dict[str, Any]] = {}


def available_languages():
    """Lingue disponibili (dai file JSON presenti in locale/)."""
    if not _LOCALE_DIR.exists():
        return [_DEFAULT_LANG]
    langs = sorted(p.stem for p in _LOCALE_DIR.glob("*.json"))
    return langs or [_DEFAULT_LANG]


def _load(lang: str) -> Dict[str, Any]:
    if lang in _cache:
        return _cache[lang]
    path = _LOCALE_DIR / f"{lang}.json"
    data: Dict[str, Any] = {}
    if path.exists():
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:  # pragma: no cover - diagnostica
            print(f"⚠️ i18n: errore caricando {path}: {exc}")
    _cache[lang] = data
    return data


def _lookup(data: Dict[str, Any], dotted: str) -> Optional[str]:
    current: Any = data
    for part in dotted.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current if isinstance(current, str) else None


def detect_language(explicit: Optional[str] = None) -> str:
    """Sceglie la lingua: esplicita > PAX_WALLET_LANG > locale di sistema > default."""
    languages = available_languages()
    if explicit:
        return explicit if explicit in languages else _DEFAULT_LANG
    env = os.environ.get("PAX_WALLET_LANG")
    if env:
        return env if env in languages else _DEFAULT_LANG
    try:
        sysloc = (_locale.getlocale()[0] or "").lower()
    except Exception:
        sysloc = ""
    for lang in languages:
        if sysloc.startswith(lang):
            return lang
    return _DEFAULT_LANG


class Translator:
    """Traduttore con fallback alla lingua di default e formattazione."""

    def __init__(self, lang: Optional[str] = None):
        self.lang = detect_language(lang)
        self._data = _load(self.lang)
        self._fallback = _load(_DEFAULT_LANG)

    def t(self, key: str, **params) -> str:
        value = _lookup(self._data, key)
        if value is None:
            value = _lookup(self._fallback, key)
        if value is None:
            value = key
        if params:
            try:
                return value.format(**params)
            except Exception:  # pragma: no cover - placeholder mancante
                return value
        return value

    __call__ = t


def N_(lang: Optional[str] = None) -> Translator:
    """Factory: restituisce un Translator per la lingua richiesta."""
    return Translator(lang)


__all__ = ["N_", "Translator", "available_languages", "detect_language"]
