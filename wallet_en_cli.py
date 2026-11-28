#!/usr/bin/env python3
"""English wrapper -> wallet_cli (multilingual PAX Wallet CLI)."""
import os

os.environ.setdefault("PAX_WALLET_LANG", "en")

from wallet_cli import main  # noqa: E402

if __name__ == "__main__":
    main()
