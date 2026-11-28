#!/usr/bin/env python3
"""
commands/__init__.py - Modulo comandi
"""

from .base import (
    CryptoAdapter,
    CRYPTO_ADAPTERS,
    register_adapter,
    get_adapter,
    get_adapter_class,
    has_adapter,
    available_cryptos,
)
from .xrp_adapter import XrpAdapter
from .xlm_adapter import XlmAdapter
from .xlm_commands import send_xlm, history_xlm, info_xlm, faucet_xlm

__all__ = [
    'send_xlm', 'history_xlm', 'info_xlm', 'faucet_xlm',
    'CryptoAdapter', 'CRYPTO_ADAPTERS', 'register_adapter', 'get_adapter',
    'get_adapter_class', 'has_adapter', 'available_cryptos', 'XrpAdapter', 'XlmAdapter',
]
