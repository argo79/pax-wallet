#!/usr/bin/env python3
"""
commands/xrp_adapter.py - Adapter XRP (XRPL) per l'interfaccia comune CryptoAdapter.

Fase R7.2: l'adapter e' un FACADE sui metodi XRP gia' presenti in wallet_backend.py.
Non sposta ancora la logica (nessuna regressione): ogni metodo delega al backend.
In R7.4 il backend verra' cablato sul registry e la logica potra' essere spostata qui.
"""

import logging
from typing import Any, Dict

from commands.base import CryptoAdapter, register_adapter

logger = logging.getLogger(__name__)


@register_adapter("XRP")
class XrpAdapter(CryptoAdapter):
    """Adapter per XRP (XRPL). Delega al backend (facade, fase R7.2)."""

    crypto_type = "XRP"

    def _require_backend(self):
        if self.backend is None:
            raise RuntimeError("XrpAdapter: backend non fornito")
        return self.backend

    # ------------------------------------------------------------------ #
    # Lettura
    # ------------------------------------------------------------------ #
    def get_balance(self, refresh: bool = True) -> Dict[str, Any]:
        return self._require_backend()._impl_get_balance(refresh)

    def get_address(self) -> Dict[str, Any]:
        return self._require_backend()._impl_get_address()

    def get_wallet_info(self) -> Dict[str, Any]:
        return self._require_backend()._impl_get_wallet_info()

    # ------------------------------------------------------------------ #
    # Invio
    # ------------------------------------------------------------------ #
    def send_payment(self, to_address: str, amount: float, memo: str = "",
                     encrypt_memo: bool = True, destination_tag: int = None) -> Dict[str, Any]:
        return self._require_backend()._impl_send_payment(
            to_address, amount, memo, encrypt_memo, destination_tag
        )

    def send_token(self, to_address: str, token: str, amount: float,
                   issuer: str = None, destination_tag: int = None) -> Dict[str, Any]:
        return self._require_backend()._impl_send_token(
            to_address, token, amount, issuer, destination_tag
        )

    # ------------------------------------------------------------------ #
    # Storico
    # ------------------------------------------------------------------ #
    def get_history(self, limit: int = 10) -> Dict[str, Any]:
        return self._require_backend()._impl_get_history(limit)

    # ------------------------------------------------------------------ #
    # Trustline
    # ------------------------------------------------------------------ #
    def get_trustlines(self, refresh: bool = True) -> Dict[str, Any]:
        return self._require_backend()._impl_get_trustlines(refresh)

    def create_trustline(self, asset: str, issuer: str, limit: float = 0) -> Dict[str, Any]:
        return self._require_backend()._impl_create_trustline(asset, issuer, limit)

    def remove_trustline(self, asset: str, issuer: str) -> Dict[str, Any]:
        return self._require_backend()._impl_remove_trustline(asset, issuer)

    # ------------------------------------------------------------------ #
    # Utility
    # ------------------------------------------------------------------ #
    def fund_testnet(self) -> Dict[str, Any]:
        return self._require_backend()._impl_fund_testnet()

    def get_account_info(self, address: str, crypto: str = None) -> Dict[str, Any]:
        return self._require_backend()._impl_get_account_info(address, crypto)

    # ------------------------------------------------------------------ #
    # Validazione
    # ------------------------------------------------------------------ #
    @classmethod
    def validate_address(cls, address: str) -> bool:
        # 1) validazione forte col core Rust (checksum)
        try:
            from core_wrapper import check_xrp_address
            return bool(check_xrp_address(address))
        except Exception:
            pass
        # 2) fallback al validatore Python esistente
        try:
            from utils.helpers import validate_xrp_address
            return bool(validate_xrp_address(address))
        except Exception:
            return super().validate_address(address)


__all__ = ["XrpAdapter"]
