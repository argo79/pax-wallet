#!/usr/bin/env python3
"""utils/constants.py — Costanti condivise (unica fonte di verità).

Centralizza conversioni, fee, URL di rete ed esploratori usati da wallet_manager,
wallet_backend e commands/*.
"""

# ============================================================
# CONVERSIONI
# ============================================================
DROPS_PER_XRP = 1_000_000      # 1 XRP = 1.000.000 drops
STROOPS_PER_XLM = 10_000_000   # 1 XLM = 10.000.000 stroops

# Epoch del ledger XRP (offset Ripple: 2000-01-01T00:00:00Z)
XRP_LEDGER_EPOCH_OFFSET = 946684800

# Fee base Stellar (in stroops)
STELLAR_BASE_FEE = 100

# ============================================================
# NODI DI RETE
# ============================================================
XRP_NODE_URLS = {
    "mainnet": "https://s1.ripple.com:51234/",
    "testnet": "https://s.altnet.rippletest.net:51234/",
    "devnet": "https://s.devnet.rippletest.net:51234/",
}

STELLAR_NODE_URLS = {
    "mainnet": "https://horizon.stellar.org",
    "testnet": "https://horizon-testnet.stellar.org",
    "devnet": "https://horizon-testnet.stellar.org",
}

STELLAR_FRIENDBOT_URL = "https://friendbot.stellar.org"

# ============================================================
# ESPLORATORI
# ============================================================
XRP_EXPLORER_URLS = {
    "mainnet": "https://xrpscan.com/account/",
    "testnet": "https://testnet.xrpl.org/accounts/",
    "devnet": "https://testnet.xrpl.org/accounts/",
}

STELLAR_EXPLORER_URLS = {
    "mainnet": "https://stellar.expert/explorer/public/account/",
    "testnet": "https://stellar.expert/explorer/testnet/account/",
    "devnet": "https://stellar.expert/explorer/testnet/account/",
}
