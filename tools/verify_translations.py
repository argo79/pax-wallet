#!/usr/bin/env python3
"""tools/verify_translations.py

Verifica la coerenza dei file di traduzione:
- stesse chiavi in tutte le lingue
- stessi segnaposto {..} per ogni chiave
Riporta anche quante chiavi IT==EN (possono essere legittime: "OK", tabelle, URL).

Uso: ./venv/bin/python tools/verify_translations.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER_RE = re.compile(r"\{[^{}]+\}")


def flatten(data, prefix=""):
    out = {}
    for key, value in data.items():
        full = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flatten(value, full))
        else:
            out[full] = value
    return out


IMPORTANT_RE = re.compile(r'(print\(|"message"\s*:|"error"\s*:)')
IT_MARKERS = (
    "à", "è", "é", "ì", "ò", "ù",
    "errore", "nessun", "saldo", "indirizzo", "importo", "invio", "richiesta",
    "disponibile", "contatto", "rubrica", "transazione", "troppo",
    "scelta", "caricato", "inviato", "crea", "nuovo", "attivo", "fallit",
    "connessione", "limite", "storico", "cancell", "elimina", "aggiunt",
)
SCAN_FILES = ["wallet_cli.py", "wallet_backend.py", "commands/xlm_commands.py"]


def report_hardcoded():
    """Report euristico di stringhe utente italiane ancora hardcoded (senza self.t/_t)."""
    total, samples = 0, []
    for name in SCAN_FILES:
        path = ROOT / name
        if not path.exists():
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if ".t(" in line or "_t(" in line or "Colors." in line or stripped.startswith("def print_"):
                continue
            if not IMPORTANT_RE.search(line):
                continue
            lowered = line.lower()
            if any(marker in lowered for marker in IT_MARKERS):
                total += 1
                samples.append(f"{name}:{lineno}: {stripped[:90]}")
    print(f"residui hardcoded IT (euristico): {total}")
    for sample in samples[:10]:
        print(f"  {sample}")
    return total


def main():
    languages = sorted(p.stem for p in (ROOT / "translations").glob("*.json"))
    if not languages:
        print("❌ Nessun file in translations/")
        return 1

    data = {
        lang: flatten(json.loads((ROOT / "translations" / f"{lang}.json").read_text(encoding="utf-8")))
        for lang in languages
    }
    base = data[languages[0]]
    errors = []

    for lang in languages[1:]:
        other = data[lang]
        only_base = set(base) - set(other)
        only_other = set(other) - set(base)
        if only_base or only_other:
            errors.append(
                f"chiavi diverse {languages[0]}/{lang}: mancanti={len(only_base)} extra={len(only_other)}"
            )
        for key in set(base) & set(other):
            if set(PLACEHOLDER_RE.findall(base[key])) != set(PLACEHOLDER_RE.findall(other[key])):
                errors.append(f"placeholder diversi: {key} ({languages[0]}/{lang})")

    same = [k for k in base if all(data[lang].get(k) == base[k] for lang in languages)]
    print(f"lingue: {languages} | chiavi: {len(base)} | it==en: {len(same)}")
    report_hardcoded()

    for err in errors:
        print(f"❌ {err}")
    if errors:
        return 1
    print("✅ Traduzioni coerenti (chiavi e segnaposto)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
