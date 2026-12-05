"""Percorsi dei dati utente con override per Android (python-for-android).

Su Android il bundle dell'app vive in ``files/app`` ed e' **rigenerato a ogni
aggiornamento dell'APK**; i dati che devono sopravvivere (wallet, rubrica,
configurazione, identita' Reticulum) vanno quindi in ``files/``
(variabile d'ambiente ``ANDROID_PRIVATE``).
"""

import os
import shutil
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent


def data_dir() -> Path:
    """Directory dei dati persistenti.

    - Android: ``ANDROID_PRIVATE`` (``files/``, sopravvive agli update dell'APK).
    - Override esplicito: ``PAXWALLET_DATA_DIR``.
    - Desktop PyInstaller (frozen/onefile): ``~/.paxwallet`` — NON la cartella
      temporanea ``_MEIxxxx`` che viene cancellata all'uscita.
    - Esecuzione da sorgente: cartella del progetto (``APP_DIR``).
    """
    private = os.environ.get("ANDROID_PRIVATE")
    if private:
        return Path(private)
    override = os.environ.get("PAXWALLET_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if getattr(sys, "frozen", False):
        return Path(os.path.expanduser("~")) / ".paxwallet"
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


# Log (solo se c'è una console reale) per far trovare subito all'utente i file
try:
    if sys.stdout is not None and not os.environ.get("ANDROID_PRIVATE"):
        print(f"[paths] dati utente in: {data_dir()}")
except Exception:
    pass
