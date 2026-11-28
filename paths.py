"""Percorsi dei dati utente con override per Android (python-for-android).

Su Android il bundle dell'app vive in ``files/app`` ed e' **rigenerato a ogni
aggiornamento dell'APK**; i dati che devono sopravvivere (wallet, rubrica,
configurazione, identita' Reticulum) vanno quindi in ``files/``
(variabile d'ambiente ``ANDROID_PRIVATE``).
"""

import os
import shutil
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent


def data_dir() -> Path:
    """Directory dei dati persistenti."""
    private = os.environ.get("ANDROID_PRIVATE")
    if private:
        return Path(private)
    return APP_DIR


def data_file(name, migrate: bool = True) -> Path:
    """Percorso di un file dati persistente.

    Se il file non esiste ma c'e' una copia "storica" accanto all'app,
    viene copiata (migrazione trasparente al primo avvio).
    """
    target = data_dir() / name
    if migrate and not target.exists():
        legacy = APP_DIR / name
        try:
            if legacy.exists() and legacy.resolve() != target.resolve():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(legacy, target)
        except OSError:
            pass
    return target


def config_path() -> Path:
    """Percorso di ``annuncio_config.json``."""
    return data_file("annuncio_config.json")


def data_path(name) -> Path:
    """Directory persistente (creata se assente)."""
    target = data_dir() / name
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return target
