#!/usr/bin/env python3
"""tools/verify_rust_signing.py

Verifica che la firma prodotta dal core Rust (Fase R2) coincida con
`xrpl-py` (XRP) e `stellar-sdk` (XLM) su transazioni costruite offline.

Uso:
    ./venv/bin/python tools/verify_rust_signing.py
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import crypto_signing as cs  # noqa: E402

from xrpl.core.binarycodec import encode  # noqa: E402
from xrpl.constants import CryptoAlgorithm  # noqa: E402
from xrpl.models.transactions import Payment  # noqa: E402
from xrpl.transaction import sign as xrpl_sign  # noqa: E402
from xrpl.wallet import Wallet as XRPWallet  # noqa: E402
from stellar_sdk import Account, Asset, Keypair, Network, TransactionBuilder  # noqa: E402

MN1 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PRIV = "90802a50aa84efb6cdb225f17c27616ea94048c179142fecf03f4712a07ea7a4"
PUB = "031d68bc1a142e6766b2bdfb006ccfe135ef2e0e2e94abb5cf5c9ab6104776fbae"
ADDR = "rHsMGQEkVNJmpGWs8XUBoTBiAAbwxZN5v3"
DEST = "rULcbakdRpXR2jRxq7xKGnKGz8BmN46up4"

_failures = []


def check(name, condition):
    if condition:
        print(f"✅ {name}")
    else:
        print(f"❌ {name}")
        _failures.append(name)


def main():
    if not cs._has("sign_xrp_message") or not cs._has("sign_ed25519_digest"):
        print("❌ wallet_core non aggiornato: mancano le funzioni di firma")
        return 1

    # --- XRP secp256k1 ---
    wallet = XRPWallet(public_key=PUB, private_key=PRIV, algorithm=CryptoAlgorithm.SECP256K1)
    payment = Payment(
        account=ADDR,
        destination=DEST,
        amount="1000000",
        fee="12",
        sequence=1,
        last_ledger_sequence=1000,
        flags=0,
    )
    reference = xrpl_sign(payment, wallet)
    ours = cs.sign(payment, wallet)
    check(
        "XRP TxnSignature == xrpl-py",
        reference.to_xrpl().get("TxnSignature") == ours.to_xrpl().get("TxnSignature"),
    )
    check(
        "XRP encoded == xrpl-py",
        encode(reference.to_xrpl()) == encode(ours.to_xrpl()),
    )

    # --- XLM ed25519 ---
    keypair = Keypair.from_mnemonic_phrase(MN1)
    base = (
        TransactionBuilder(
            source_account=Account(keypair.public_key, 1),
            network_passphrase=Network.TESTNET_NETWORK_PASSPHRASE,
            base_fee=100,
        )
        .append_payment_op(keypair.public_key, Asset.native(), "1")
        .set_timeout(100)
        .build()
    )
    ref_xlm = copy.deepcopy(base)
    ref_xlm.sign(keypair)
    our_xlm = cs.sign_xlm_transaction(copy.deepcopy(base), keypair)
    check("XLM XDR == stellar-sdk", ref_xlm.to_xdr() == our_xlm.to_xdr())

    print()
    if _failures:
        print(f"❌ {len(_failures)} verifiche fallite")
        return 1
    print("✅ Tutte le verifiche di firma superate")
    return 0


if __name__ == "__main__":
    sys.exit(main())
