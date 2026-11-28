#!/usr/bin/env python3
"""tools/verify_rust_derivation.py

Verifica che la derivazione del core Rust (Fase R1) coincida byte-per-byte con
la derivazione Python di riferimento, e che i dispatcher R3 producano gli stessi
risultati. Usa una data dir temporanea per NON toccare i wallet reali.

Uso:
    ./venv/bin/python tools/verify_rust_derivation.py
"""
import os
import sys
import tempfile

# Deve essere impostato PRIMA di importare wallet_manager (DATA_DIR a import-time).
_TMP = tempfile.mkdtemp(prefix="pax_r3_")
os.environ["XRPWALLET_DATA_DIR"] = _TMP

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)

from stellar_sdk import Keypair  # noqa: E402

import wallet_manager as wm  # noqa: E402
from wallet_manager import HybridXRPManager  # noqa: E402

MN1 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
MN2 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art"

VECTORS = [
    (MN1, ""),
    (MN2, ""),
    (MN1, "secretpass"),
    (MN2, "1234"),
]

_failures = []


def check(name, rust_value, py_value):
    if rust_value != py_value:
        _failures.append(name)
        print(f"❌ {name}\n   rust: {rust_value}\n   py  : {py_value}")
    else:
        print(f"✅ {name}")


def main():
    if not getattr(wm, "CORE_AVAILABLE", False):
        print("❌ wallet_core non disponibile: impossibile verificare")
        return 1

    rust = wm._rust
    required = [
        "derive_xrp_keys",
        "xrp_keys_from_private",
        "derive_xlm_keys",
        "check_xrp_address",
        "check_xlm_address",
    ]
    missing = [name for name in required if not hasattr(rust, name)]
    if missing:
        print(f"❌ wallet_core non aggiornato, mancano: {', '.join(missing)}")
        return 1

    mgr = HybridXRPManager(data_file="_verify_wallet_data.json")

    print("\n=== A. Rust vs Python (primitive) ===")
    for mn, ph in VECTORS:
        check(
            f"XRP mnemonic ph={ph!r}",
            rust.derive_xrp_keys(mn, ph),
            mgr._derive_secp256k1_from_mnemonic_coinomi(mn, ph),
        )
        keypair = Keypair.from_mnemonic_phrase(mn, passphrase=ph)
        check(
            f"XLM mnemonic ph={ph!r}",
            rust.derive_xlm_keys(mn, ph),
            (keypair.secret, keypair.public_key),
        )

    private_key = rust.derive_xrp_keys(MN1, "")[0]
    check(
        "XRP private->pub/addr",
        rust.xrp_keys_from_private(private_key),
        mgr._private_key_to_keypair_standard(private_key),
    )

    print("\n=== B. Dispatcher R3 vs Python ===")
    for mn, ph in VECTORS:
        check(
            f"dispatcher XRP ph={ph!r}",
            mgr._xrp_from_mnemonic(mn, ph),
            mgr._derive_secp256k1_from_mnemonic_coinomi(mn, ph),
        )
        keypair = Keypair.from_mnemonic_phrase(mn, passphrase=ph)
        check(
            f"dispatcher XLM ph={ph!r}",
            mgr._xlm_from_mnemonic(mn, ph),
            (keypair.secret, keypair.public_key),
        )
    check(
        "dispatcher XRP private",
        mgr._xrp_from_private(private_key),
        mgr._private_key_to_keypair_standard(private_key),
    )

    print("\n=== C. End-to-end import (path R3, data dir temporanea) ===")
    try:
        res_xrp = mgr._import_bip39_coinomi(MN1, "")
        check(
            "import coinomi address",
            res_xrp["first_address"],
            "rHsMGQEkVNJmpGWs8XUBoTBiAAbwxZN5v3",
        )
        mgr.crypto_type = "XLM"
        res_xlm = mgr._import_bip39_as_stellar(MN1, "")
        check(
            "import stellar address",
            res_xlm["first_address"],
            "GB3JDWCQJCWMJ3IILWIGDTQJJC5567PGVEVXSCVPEQOTDN64VJBDQBYX",
        )
    except Exception as exc:  # pragma: no cover - diagnostica
        _failures.append("end-to-end")
        print(f"❌ end-to-end: {exc}")

    print("\n=== D. Create / get_wallet / derive XLM (path R3) ===")
    try:
        created = HybridXRPManager(data_file="_verify_create.json")
        created.create_new_wallet_bip39(strength=128)
        check(
            "create XRP address",
            created._correct_address,
            rust.derive_xrp_keys(created.seed_phrase, "")[2],
        )
        check(
            "get_wallet XRP address",
            created.get_wallet().classic_address,
            created._correct_address,
        )

        created_xlm = HybridXRPManager(data_file="_verify_create_xlm.json")
        created_xlm.create_new_wallet_stellar(strength=128)
        check(
            "create XLM address",
            created_xlm._correct_address,
            rust.derive_xlm_keys(created_xlm.seed_phrase, "")[1],
        )

        derived = HybridXRPManager(data_file="_verify_derived.json")
        derived.seed_phrase = MN1
        derived.crypto_type = "XLM"
        derived.base_seed_stellar = None
        derived._correct_address = None
        got = derived._get_stellar_wallet("test", 1)
        check(
            "derived XLM (test:1)",
            (got["secret_key"], got["address"]),
            rust.derive_xlm_keys(MN1, "test:1"),
        )
    except Exception as exc:  # pragma: no cover - diagnostica
        _failures.append("create/get")
        print(f"❌ create/get: {exc}")

    print()
    if _failures:
        print(f"❌ {len(_failures)} verifiche fallite")
        return 1
    print("✅ Tutte le verifiche superate")
    return 0


if __name__ == "__main__":
    sys.exit(main())
