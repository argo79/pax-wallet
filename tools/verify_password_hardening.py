#!/usr/bin/env python3
"""tools/verify_password_hardening.py

R6.2: verifica che il cambio password usi un controllo CRITTOGRAFICO
(decifratura round-trip) e ri-cifri correttamente i wallet (old -> new).

Uso: ./venv/bin/python tools/verify_password_hardening.py
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

failures = []


def check(name, condition):
    print(("✅ " if condition else "❌ ") + name)
    if not condition:
        failures.append(name)


def main():
    tmp = tempfile.mkdtemp(prefix="pax_pwd_")
    old_cwd = os.getcwd()
    try:
        os.chdir(tmp)
        from core_wrapper import encrypt_wallet

        os.makedirs("wallets", exist_ok=True)
        Path("wallets/t.json").write_text(encrypt_wallet('{"k": 1}', "p1"), encoding="utf-8")

        from wallet_backend import create_backend

        backend = create_backend(password="p1", lang="it")
        check("password corretta riconosciuta", backend._password_is_valid("p1"))
        check("password errata rifiutata", not backend._password_is_valid("wrong"))

        bad = backend.change_password("wrong", "x")
        check("change_password con vecchia errata fallisce", bad.get("success") is False)

        ok = backend.change_password("p1", "p2")
        check("change_password con vecchia corretta riesce", ok.get("success") is True)
        check("nuova password ora valida", backend._password_is_valid("p2"))
        check("vecchia password non più valida", not backend._password_is_valid("p1"))
    finally:
        os.chdir(old_cwd)
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if failures:
        print(f"❌ {len(failures)} verifiche fallite")
        return 1
    print("✅ Hardening password verificato")
    return 0


if __name__ == "__main__":
    sys.exit(main())
