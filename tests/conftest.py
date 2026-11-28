"""Configurazione condivisa pytest per i test di PAX Wallet."""
import sys
from pathlib import Path

# Assicura che la root del progetto sia importabile (wallet_backend, commands, ...)
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MNEMONIC = (
    "abandon abandon abandon abandon abandon abandon "
    "abandon abandon abandon abandon abandon about"
)
