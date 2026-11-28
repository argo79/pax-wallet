#!/usr/bin/env python3
"""
commands/xlm_adapter.py - Adapter XLM (Stellar) per l'interfaccia comune CryptoAdapter.

Fase R7.3: l'adapter e' un FACADE sui metodi del backend (che gia' gestiscono XLM).
Nessuna logica spostata, nessuna regressione: ogni metodo delega al backend.
Il backend, per XLM, instrada gia' su commands/xlm_commands.py (send/history/faucet)
attraverso il meccanismo _run_xlm_command.
"""

import logging
from typing import Any, Dict

from commands.base import CryptoAdapter, register_adapter

logger = logging.getLogger(__name__)


@register_adapter("XLM")
class XlmAdapter(CryptoAdapter):
    """Adapter per XLM (Stellar). Delega al backend (facade, fase R7.3)."""

    crypto_type = "XLM"

    def _require_backend(self):
        if self.backend is None:
            raise RuntimeError("XlmAdapter: backend non fornito")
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
        # Il backend instrada gia' XLM su send_xlm (xlm_commands) via _run_xlm_command.
        return self._require_backend()._impl_send_payment(
            to_address, amount, memo, encrypt_memo, destination_tag
        )

    def send_token(self, to_address: str, token: str, amount: float,
                   issuer: str = None, destination_tag: int = None) -> Dict[str, Any]:
        # Delega al backend: per XLM l'invio di issued asset non e' supportato
        # dal backend attuale (comportamento invariato rispetto a oggi).
        return self._require_backend()._impl_send_token(
            to_address, token, amount, issuer, destination_tag
        )

    # ------------------------------------------------------------------ #
    # Storico
    # ------------------------------------------------------------------ #
    def get_history(self, limit: int = 10) -> Dict[str, Any]:
        # Il backend gestisce gia' il ramo XLM (Horizon) in get_history.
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
        # Per XLM il backend usa faucet_xlm (friendbot).
        return self._require_backend()._impl_fund_testnet()

    def get_account_info(self, address: str, crypto: str = None) -> Dict[str, Any]:
        # Forza il routing XLM se non specificato.
        return self._require_backend()._impl_get_account_info(address, crypto or "XLM")

    # ------------------------------------------------------------------ #
    # Validazione
    # ------------------------------------------------------------------ #
    @classmethod
    def validate_address(cls, address: str) -> bool:
        # 1) validazione forte col core Rust (checksum StrKey)
        try:
            from core_wrapper import check_xlm_address
            return bool(check_xlm_address(address))
        except Exception:
            pass
        # 2) fallback al validatore Python esistente
        try:
            from utils.helpers import validate_xlm_address
            return bool(validate_xlm_address(address))
        except Exception:
            return super().validate_address(address)


__all__ = ["XlmAdapter"]
