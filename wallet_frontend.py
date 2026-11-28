#!/usr/bin/env python3
"""Backward-compatible wrapper (default: italiano) -> wallet_cli multilingua."""
import os

os.environ.setdefault("PAX_WALLET_LANG", "it")

from wallet_cli import main  # noqa: E402

if __name__ == "__main__":
    main()
