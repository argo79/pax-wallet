#!/usr/bin/env python3
"""English wrapper -> paxwallet (multilingual PAX Wallet CLI)."""
import os

os.environ.setdefault("PAX_WALLET_LANG", "en")

from paxwallet import main  # noqa: E402

if __name__ == "__main__":
    main()
