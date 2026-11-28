#!/usr/bin/env python3
"""
commands/base.py - Livello intermedio: interfaccia comune degli adapter crypto + registry.

Filosofia:
    Ogni blockchain/crypto espone le stesse operazioni tramite un "adapter"
    (CryptoAdapter). Il backend e la CLI parlano SOLO con questa interfaccia e
    scelgono l'adapter concreto in base a `crypto_type` ("XRP", "XLM", ...).

    Aggiungere una nuova crypto = creare commands/<crypto>_adapter.py che estende
    CryptoAdapter e registrarlo con @register_adapter("<CRYPTO>"). Nessuna
    modifica al backend.

Nota: il ciclo di vita dei wallet (create/import/switch/list/remove) NON e'
      di competenza dell'adapter: resta nel backend (orchestrazione).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Type


class CryptoAdapter(ABC):
    """Contratto unico che ogni adapter di blockchain/crypto deve implementare."""

    crypto_type: str = ""
    network: str = "testnet"

    def __init__(self, manager=None, backend=None):
        self.manager = manager
        self.backend = backend

    # ------------------------------------------------------------------ #
    # Lettura
    # ------------------------------------------------------------------ #
    @abstractmethod
    def get_balance(self, refresh: bool = True) -> Dict[str, Any]:
        """Saldo del wallet attivo -> {'success', 'balance', 'crypto', 'message'}."""

    @abstractmethod
    def get_address(self) -> Dict[str, Any]:
        """Indirizzo del wallet attivo -> {'success', 'address', ...}."""

    @abstractmethod
    def get_wallet_info(self) -> Dict[str, Any]:
        """Info riepilogative del wallet attivo."""

    # ------------------------------------------------------------------ #
    # Invio
    # ------------------------------------------------------------------ #
    @abstractmethod
    def send_payment(
        self,
        to_address: str,
        amount: float,
        memo: str = "",
        encrypt_memo: bool = True,
        destination_tag: int = None,
    ) -> Dict[str, Any]:
        """Invia un pagamento nativo -> {'success', 'tx_hash', 'message'}."""

    @abstractmethod
    def send_token(
        self,
        to_address: str,
        token: str,
        amount: float,
        issuer: str = None,
        destination_tag: int = None,
    ) -> Dict[str, Any]:
        """Invia un token (issued asset) -> {'success', 'tx_hash', 'message'}."""

    # ------------------------------------------------------------------ #
    # Storico
    # ------------------------------------------------------------------ #
    @abstractmethod
    def get_history(self, limit: int = 10) -> Dict[str, Any]:
        """Storico transazioni -> {'success', 'transactions', 'message'}."""

    # ------------------------------------------------------------------ #
    # Trustline
    # ------------------------------------------------------------------ #
    @abstractmethod
    def get_trustlines(self, refresh: bool = True) -> Dict[str, Any]:
        """Elenco trustline -> {'success', 'trustlines', 'message'}."""

    @abstractmethod
    def create_trustline(self, asset: str, issuer: str, limit: float = 0) -> Dict[str, Any]:
        """Crea una trustline."""

    @abstractmethod
    def remove_trustline(self, asset: str, issuer: str) -> Dict[str, Any]:
        """Rimuove una trustline."""

    # ------------------------------------------------------------------ #
    # Utility
    # ------------------------------------------------------------------ #
    @abstractmethod
    def fund_testnet(self) -> Dict[str, Any]:
        """Ottiene fondi di test (solo testnet)."""

    @abstractmethod
    def get_account_info(self, address: str, crypto: str = None) -> Dict[str, Any]:
        """Info di un account/indirizzo."""

    @classmethod
    def validate_address(cls, address: str) -> bool:
        """Valida un indirizzo (override consigliato, default permissivo)."""
        return bool(address and str(address).strip())


# ---------------------------------------------------------------------- #
# Registry
# ---------------------------------------------------------------------- #
CRYPTO_ADAPTERS: Dict[str, Type[CryptoAdapter]] = {}


def _register(crypto_type: str, adapter_cls: Type[CryptoAdapter]) -> Type[CryptoAdapter]:
    if not isinstance(crypto_type, str) or not crypto_type:
        raise ValueError("crypto_type deve essere una stringa non vuota")
    key = crypto_type.upper()
    adapter_cls.crypto_type = key
    CRYPTO_ADAPTERS[key] = adapter_cls
    return adapter_cls


def register_adapter(crypto_type: str, adapter_cls: Type[CryptoAdapter] = None):
    """Registra un adapter. Usabile come decoratore o come funzione.

    @register_adapter("XRP")
    class XrpAdapter(CryptoAdapter): ...

    oppure:  register_adapter("XRP", XrpAdapter)
    """
    if adapter_cls is None:
        def decorator(cls: Type[CryptoAdapter]) -> Type[CryptoAdapter]:
            return _register(crypto_type, cls)
        return decorator
    return _register(crypto_type, adapter_cls)


def get_adapter_class(crypto_type: str) -> Type[CryptoAdapter]:
    """Restituisce la classe adapter per crypto_type (normalizzata a uppercase)."""
    key = (crypto_type or "").upper()
    if key not in CRYPTO_ADAPTERS:
        raise ValueError(
            f"Crypto '{crypto_type}' non registrata. "
            f"Disponibili: {available_cryptos() or 'nessuna'}"
        )
    return CRYPTO_ADAPTERS[key]


def get_adapter(crypto_type: str, *args, **kwargs) -> CryptoAdapter:
    """Istanzia l'adapter per crypto_type."""
    return get_adapter_class(crypto_type)(*args, **kwargs)


def has_adapter(crypto_type: str) -> bool:
    """True se esiste un adapter registrato per crypto_type."""
    return (crypto_type or "").upper() in CRYPTO_ADAPTERS


def available_cryptos() -> List[str]:
    """Lista ordinata delle crypto registrate."""
    return sorted(CRYPTO_ADAPTERS)


__all__ = [
    "CryptoAdapter",
    "CRYPTO_ADAPTERS",
    "register_adapter",
    "get_adapter",
    "get_adapter_class",
    "has_adapter",
    "available_cryptos",
]
