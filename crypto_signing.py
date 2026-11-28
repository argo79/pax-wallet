#!/usr/bin/env python3
"""crypto_signing.py — Firma delle transazioni con il core Rust (Fase R2).

Offre un'interfaccia drop-in rispetto a `xrpl.transaction` per l'invio XRP:
    from crypto_signing import autofill, sign, submit_and_wait, autofill_and_sign

- XRP: replica `xrpl.transaction.sign` (stesso `SigningPubKey` + `encode_for_signing`)
  ma la firma crittografica è prodotta dal core Rust (secp256k1 / ed25519).
- XLM: `sign_xlm_transaction(transaction, keypair)` firma l'hash della
  transazione con ed25519 del core Rust e allega la `DecoratedSignature`.

Se il core Rust non espone le primitive (es. .so/.dll non aggiornato), si usa
automaticamente il percorso originale della libreria (fallback trasparente).
"""
import logging

from xrpl.core.binarycodec import encode_for_signing
from xrpl.models.transactions import Transaction as XRPTransaction
from xrpl.transaction import autofill, submit_and_wait  # re-export
from xrpl.transaction import sign as _xrpl_sign
from xrpl.transaction import autofill_and_sign as _xrpl_autofill_and_sign

logger = logging.getLogger(__name__)

try:
    import wallet_core as _rust

    _CORE_AVAILABLE = True
except ImportError:  # pragma: no cover - ambienti senza core
    _rust = None
    _CORE_AVAILABLE = False


def _has(name: str) -> bool:
    return _CORE_AVAILABLE and hasattr(_rust, name)


def _xrp_algorithm(wallet) -> str:
    """ed25519 se la private key ha il prefisso 'ED' (formato xrpl), altrimenti secp256k1."""
    private_key = getattr(wallet, "private_key", "") or ""
    return "ed25519" if private_key.upper().startswith("ED") else "secp256k1"


def sign_xrp_message(message: bytes, private_key: str, algorithm: str) -> str:
    """Firma bytes XRP con il core Rust; fallback a xrpl keypairs."""
    if _has("sign_xrp_message"):
        try:
            return _rust.sign_xrp_message(message.hex(), private_key, algorithm)
        except Exception as exc:  # pragma: no cover - diagnostica
            logger.warning("Rust sign_xrp_message fallito, fallback xrpl-py: %s", exc)
    from xrpl.core import keypairs

    return keypairs.sign(message, private_key)


def sign(transaction, wallet):
    """Firma una transazione XRP con il core Rust (output identico a xrpl.transaction.sign)."""
    if not _has("sign_xrp_message"):
        return _xrpl_sign(transaction, wallet)
    try:
        tx_json = transaction.to_xrpl()
        tx_json["SigningPubKey"] = wallet.public_key
        signing_data = bytes.fromhex(encode_for_signing(tx_json))
        signature = _rust.sign_xrp_message(
            signing_data.hex(), wallet.private_key, _xrp_algorithm(wallet)
        )
        tx_json["TxnSignature"] = signature
        return XRPTransaction.from_xrpl(tx_json)
    except Exception as exc:  # pragma: no cover - diagnostica
        logger.warning("Rust sign XRP fallito, fallback xrpl-py: %s", exc)
        return _xrpl_sign(transaction, wallet)


def autofill_and_sign(transaction, client, wallet, *args, **kwargs):
    """Drop-in di xrpl.transaction.autofill_and_sign (autofill + firma Rust)."""
    if not _has("sign_xrp_message"):
        return _xrpl_autofill_and_sign(transaction, client, wallet, *args, **kwargs)
    try:
        return sign(autofill(transaction, client, *args, **kwargs), wallet)
    except Exception as exc:  # pragma: no cover - diagnostica
        logger.warning("Rust autofill_and_sign fallito, fallback xrpl-py: %s", exc)
        return _xrpl_autofill_and_sign(transaction, client, wallet, *args, **kwargs)


def sign_xlm_transaction(transaction, keypair):
    """Firma una transazione XLM con ed25519 del core Rust; fallback a stellar-sdk."""
    if not _has("sign_ed25519_digest"):
        transaction.sign(keypair)
        return transaction
    try:
        from stellar_sdk.decorated_signature import DecoratedSignature
        from stellar_sdk.exceptions import SignatureExistError

        tx_hash = transaction.hash()
        seed = keypair.raw_secret_key()
        signature = bytes.fromhex(
            _rust.sign_ed25519_digest(tx_hash.hex(), seed.hex())
        )
        decorated = DecoratedSignature(keypair.signature_hint(), signature)
        if decorated in transaction.signatures:
            raise SignatureExistError("The keypair has already signed.")
        transaction.signatures.append(decorated)
        return transaction
    except SignatureExistError:
        raise
    except Exception as exc:  # pragma: no cover - diagnostica
        logger.warning("Rust sign XLM fallito, fallback stellar-sdk: %s", exc)
        transaction.sign(keypair)
        return transaction
