#!/usr/bin/env python3
"""Wrapper italiano -> paxwallet (CLI multilingua PAX Wallet)."""
import os

os.environ.setdefault("PAX_WALLET_LANG", "it")

from paxwallet import main  # noqa: E402

if __name__ == "__main__":
    main()
