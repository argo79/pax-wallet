<p align="center">
  <img src="./img/logo.png" alt="PAX Wallet Logo" width="400">
</p>

---

# 🕊️ PAX Wallet

> **Payment Autonomous eXchange — Peace Through Free Money**

**🌍 Languages:** **English** · [Italiano](README.it.md) · [Español](README.es.md) · [Русский](README.ru.md) · *[add your language](#adding-a-new-language)*

[![Version](https://img.shields.io/badge/version-v1.2.0-blue.svg)](https://github.com/argo79/pax-wallet/releases)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://opensource.org/license/gpl-3.0)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Rust](https://img.shields.io/badge/Rust-stable-orange?logo=rust)](https://www.rust-lang.org/)
[![Reticulum](https://img.shields.io/badge/Network-Reticulum-red)](https://github.com/markqvist/Reticulum)

---

## 📖 Overview

**PAX Wallet** is a free, decentralized, **self-custodial** wallet for peer-to-peer payments over the **Reticulum** mesh network, with native support for **XRP (XRPL)** and **XLM (Stellar)**.

🕊️ **PAX** is Latin for **Peace** and stands for **P**ayment **A**utonomous e**X**change.

Part of **HOPE — Human Open Payment Ecosystem**:

- 🌍 Borderless finance
- 🔓 Permissionless payments
- 🤝 Peer-to-peer networking
- 🛡️ Self-custodial keys
- 💸 Near-zero fees

<img src="./img/archi-tech.png" alt="PAX Wallet architecture" width="1024">

---

## 🧭 Design Philosophy

PAX Wallet follows a strict separation of concerns. Each layer has one job and one direction of dependency:

| Layer | Language | Responsibility |
|-------|----------|----------------|
| **Core** | Rust (`src/keys.rs`, `src/sign.rs`, `src/crypto.rs`) | Key derivation (BIP32/BIP39), address encoding, transaction signing, AES-256-GCM encryption |
| **Orchestration** | Python (`wallet_backend.py`, `wallet_manager.py`) | Wallet lifecycle, networking, Reticulum, storage, i18n |
| **Crypto adapters** | Python (`commands/base.py`, `commands/*_adapter.py`) | One adapter per blockchain behind a common interface + registry |
| **Interfaces** | Python (`paxwallet.py`, desktop GUI, Android) | CLI / TUI / GUI |

**Rule of thumb:** *Rust does cryptography and signing; Python does networking, orchestration and UI.*

See [Crypto Adapter Architecture](#-crypto-adapter-architecture) for how chains are plugged in.

---

## 🌐 Multilingual

The project has **two independent** internationalization layers, both easy to extend:

### 1. Application UI / messages — JSON per language

```text
translations/
├── en.json   # English
├── it.json   # Italiano
└── ru.json   # Russian / Русский
```

### Desktop GUI — JSON per language

```text
translations/gui/
├── en.json   # English
├── it.json   # Italiano
├── es.json   # Español
└── ru.json   # Русский
```

The desktop GUI (`ui/translations.py`) loads these files — same "one language, one JSON" principle.

- Language selection: `--lang <code>` → `PAX_WALLET_LANG` env → system locale → fallback `it`.
- Missing keys fall back to the default language, then to the key name itself — a partial file never breaks the app.
- **Add a language:** copy `translations/en.json` to `translations/<code>.json`, translate the **values**, keep the **keys** and placeholders (`{name}`) unchanged. No code change required.

### 2. Documentation — one file per language

```text
README.md        # English (default, shown by GitHub)
README.ru.md     # Русский
README.<code>.md # your language
```

### Adding a new language

1. **App:** add `translations/<code>.json` (same keys as `en.json`).
2. **Docs:** copy `README.md` to `README.<code>.md` and translate it.
3. Add the new link to the **Languages** line at the top of every README.

Verify UI translations at any time:

```bash
./venv/bin/python tools/verify_translations.py
```

---

## 🔧 Technical Specifications

| Component | Technology |
|-----------|------------|
| **Core engine** | Rust (`wallet_core.so` / `wallet_core.dll`) |
| **Orchestration** | Python 3.11+ |
| **Networking** | Reticulum (RNS) |
| **Storage** | SQLite3 + encrypted JSON wallets |
| **Cryptography** | secp256k1 (ECDSA), Ed25519, SHA-256/512, Base58, BIP32, BIP39, AES-256-GCM |
| **XRP support** | `xrpl-py` |
| **XLM support** | `stellar-sdk` |

---

## 🧩 Crypto Adapter Architecture

Every supported blockchain is implemented as an **adapter** behind a common interface, and registered in a registry. This keeps the backend chain-agnostic.

```text
paxwallet / GUI / Android
        │
        ▼
wallet_backend.py          # orchestrator (session, password, network, Reticulum)
        │  self._get_adapter()  ->  get_adapter(crypto_type)
        ▼
commands/base.py           # CryptoAdapter (interface) + CRYPTO_ADAPTERS (registry)
        ├── commands/xrp_adapter.py   @register_adapter("XRP")
        └── commands/xlm_adapter.py   @register_adapter("XLM")
                 │
                 ▼
        wallet_manager.py  ->  crypto_signing / Rust core
```

### The `CryptoAdapter` interface

```python
class CryptoAdapter(ABC):
    crypto_type: str = ""

    def get_balance(self, refresh: bool = True) -> dict: ...
    def get_address(self) -> dict: ...
    def get_wallet_info(self) -> dict: ...
    def send_payment(self, to_address, amount, memo="", encrypt_memo=True, destination_tag=None) -> dict: ...
    def send_token(self, to_address, token, amount, issuer=None, destination_tag=None) -> dict: ...
    def get_history(self, limit: int = 10) -> dict: ...
    def get_trustlines(self, refresh: bool = True) -> dict: ...
    def create_trustline(self, asset, issuer, limit=0) -> dict: ...
    def remove_trustline(self, asset, issuer) -> dict: ...
    def fund_testnet(self) -> dict: ...
    def get_account_info(self, address, crypto=None) -> dict: ...
    @classmethod
    def validate_address(cls, address: str) -> bool: ...
```

### Adding a new blockchain (example: BTC)

1. Create `commands/btc_adapter.py`:

```python
from commands.base import CryptoAdapter, register_adapter

@register_adapter("BTC")
class BtcAdapter(CryptoAdapter):
    crypto_type = "BTC"
    def get_balance(self, refresh=True): ...
    # ... implement the rest of the interface ...
```

2. Import it in `commands/__init__.py`:

```python
from .btc_adapter import BtcAdapter
```

3. Done. The backend routes automatically via `get_adapter(crypto_type)` — **no changes to the backend**.

Tests live in `tests/` (unittest):

```bash
./venv/bin/python -m unittest discover -s tests -v
```

---

## 🛡️ Security & Cryptography

### Rust core

- ✅ Memory-safe architecture (ownership model, no GC)
- ✅ Compile-time type safety
- ✅ High-performance cryptographic operations
- ✅ Safe Python bindings via `pyo3` FFI
- ✅ Rust-first with a **Python fallback** when a platform binary is not yet rebuilt

### Cryptographic standards

| Standard | Purpose |
|----------|---------|
| **BIP39** | 12/24-word mnemonic recovery |
| **BIP32** | Hierarchical deterministic derivation (`m/44'/144'/...` XRP, `m/44'/148'/...` XLM) |
| **secp256k1 / ECDSA** | XRP signatures (RFC6979 deterministic nonce) |
| **Ed25519** | XLM signatures |
| **SHA-256 / SHA-512** | Hashing |
| **Base58 / StrKey** | Address encoding (XRP / Stellar) |
| **AES-256-GCM + PBKDF2** | Encrypted wallet storage |

### Security hardening

- 🔐 Key derivation, address generation and transaction signing happen in the **Rust core**.
- 🔐 **Mnemonic is never persisted in plaintext** in the local Rust DB.
- 🔐 Password verification is **cryptographic** (decrypt round-trip), never a plaintext comparison.
- 🔐 Deterministic signatures (RFC6979) — no nonce reuse.
- 🔐 Transactions can be relayed through Reticulum; gateways never custody funds.

---

## 🚀 Features

<img src="./img/mappa-generale.png" alt="PAX Wallet scenario" width="1024">

### Wallet management

| Feature | Status |
|---------|--------|
| Create HD wallet | ✅ |
| Import wallet (BIP39 / private key / Stellar seed / Xaman numbers) | ✅ |
| Multi-wallet support | ✅ |
| Child address derivation (XRP) | ✅ |
| Balance check | ✅ |
| Encrypted storage + backup/restore | ✅ |

### Transactions

| Feature | Status |
|---------|--------|
| Send XRP | ✅ |
| Send XLM | ✅ |
| Token transfers | ✅ |
| Trustlines | ✅ |
| Transaction memos | ✅ |
| Transaction history | ✅ |
| Multi-signature | 🚧 Planned |
| Cold-storage signing | 🚧 Planned |

### Reticulum integration

| Feature | Status |
|---------|--------|
| Gateway mode | ✅ |
| Peer discovery | ✅ |
| Gateway metrics | ✅ |
| Mesh routing | ✅ |
| Offline store & forward | ✅ |

---

## 📥 Supported Import Formats

**🌱 BIP39 mnemonic (12/24 words)**
```text
abandon abandon abandon abandon abandon abandon
abandon abandon abandon abandon abandon about
```

**🔑 XRP private key**
```text
E4A1F8B3C29D6E7F80123456789ABCDEF0123456789ABCDEF0123456789ABCD
```

**⭐ Stellar private key (StrKey)**
```text
SA4KQ7M9X2Y5N8P3R6T1V4W7Z0B2C5D8E1F4G7H0J3K6L9M2N5P8Q1R4T7V
```

**📱 Xaman numeric backup**
```text
123456-654321-987654-112233-445566-778899-123456-654321
```

> ⚠️ All values above are **examples only** and cannot access any real wallet.

---

## 🏗️ Architecture

```mermaid
flowchart TB
    UI[Python CLI / TUI / GUI / Android] --> BE[wallet_backend.py<br/>orchestration]
    BE -->|get_adapter crypto_type| REG[commands/base.py<br/>CryptoAdapter + registry]
    REG --> XRP[commands/xrp_adapter.py]
    REG --> XLM[commands/xlm_adapter.py]
    REG -. future .-> BTC[commands/btc_adapter.py]
    XRP --> MGR[wallet_manager.py]
    XLM --> MGR
    MGR --> CORE[Rust core<br/>keys / signing / crypto]
    MGR --> NET[XRP / Stellar networks]
    BE --> RET[Reticulum mesh]
```

---

## 📦 Installation

### From release (recommended)

Download the latest binaries (**v1.2.0**) from the
[Releases page](https://github.com/argo79/pax-wallet/releases/latest):

| Asset | Platform |
|-------|----------|
| `paxwallet-en` / `paxwallet-it` | Linux CLI (English / Italiano) |
| `paxwallet-gui` | Linux desktop GUI (PySide6) |
| `paxwallet-kivy-android-release.apk` | Android app |

**Linux CLI**
```bash
curl -L -o paxwallet-en \
  https://github.com/argo79/pax-wallet/releases/download/v1.2.0/paxwallet-en
chmod +x paxwallet-en
./paxwallet-en interactive
```

**Android** — install `paxwallet-kivy-android-release.apk` (allow "install from unknown sources").

**Windows** — build `paxwallet-en.exe` with `build_windows.ps1` (needs `wallet_core.dll`):
```powershell
paxwallet-en.exe interactive
```

### From source

```bash
python3.12 -m venv venv
source venv/bin/activate
git clone https://github.com/argo79/pax-wallet.git
cd pax-wallet
pip install -r requirements.txt
```

If you have problems with the cryptographic / coincurve libraries:
```bash
pip install coincurve==19.0.0
```

Build the Rust core (optional — pre-built libs are included):
```bash
./build_rust_core.sh   # produces lib/libwallet_core_linux.so and wallet_core.so
```

Build the executables:
```bash
./build_wallet.sh      # produces dist/paxwallet-en and dist/paxwallet-it
```

Run:
```bash
python3 paxwallet_en.py interactive   # or paxwallet_it.py
./venv/bin/python paxwallet.py --lang en interactive
```

### Dependencies
```txt
bip32>=3.0.0
mnemonic>=0.20
xrpl-py>=4.0.0
stellar-sdk>=10.0.0
cryptography>=41.0.0
ecdsa>=0.18.0
base58>=2.1.0
RNS>=0.5.0
colorama>=0.4.6
```

---

## 🖥️ CLI Commands

```text
interactive                         launch interactive menu
create --name NAME                  create a new wallet
import --seed SEED                  import a wallet from seed
balance                             show wallet balance
address                             show wallet address
send --to ADDR --amount X           send a payment
history                             show transaction history
info                                show wallet details
list-wallets                        list all saved wallets
switch NAME                         switch the active wallet
trustlines                          show trustlines (XRP)
trustline-set ASSET ISSUER          create a trustline
trustline-remove ASSET              remove a trustline
send-token --token TOKEN            send a custom token
```

Language flag:
```bash
paxwallet.py --lang en interactive
paxwallet.py --lang it interactive
```

### Reticulum commands (interactive)

```text
Status                 show gateway status
Avvia gateway          start gateway mode
Ferma gateway          stop gateway mode
Scopri gateway         discover gateways on the network
Scopri wallet          discover wallets on the network
Peer metriche          show peer metrics table
Miglior gateway        find the best gateway for an asset
Richiedi info gateway  request gateway info
Invia transazione      send a transaction via Reticulum
```

### 🛰️ Run the gateway in the background (VPS / server, systemd)

The Reticulum gateway runs headless with `--gateway` and is meant to be managed
by **systemd**. The installer **`install_gateway.sh`** automates everything: it
downloads the binary from the release (if missing), creates a dedicated service
user, writes the Reticulum + gateway configs, installs the systemd unit and
starts the service.

**One-shot install on the server:**

```bash
# 1) get the installer
curl -L -o install_gateway.sh \
  https://raw.githubusercontent.com/argo79/pax-wallet/master/install_gateway.sh
chmod +x install_gateway.sh

# 2) run it (asks for language, gateway name, internet/TOR, wallet password, ...)
sudo ./install_gateway.sh
```

What the wizard does:
- downloads `paxwallet-en` / `paxwallet-it` from the **v1.2.0** release when the
  binary is not found (x86_64; on ARM64 build locally in a venv first);
- creates the system user `paxwallet` and installs the binary in `/opt/paxwallet`;
- writes `/home/paxwallet/.paxwallet/annuncio_config.json` (gateway settings);
- writes `/home/paxwallet/.reticulum/config` with a **`BackboneInterface` server**
  on TCP `0.0.0.0:4242`, so remote Android clients can connect;
- stores the wallet password in `/home/paxwallet/.paxwallet.env` (mode `600`);
- installs and starts the unit **`paxwallet-gateway.service`**.

**Manage the service:**

```bash
sudo systemctl status  paxwallet-gateway
sudo journalctl -u paxwallet-gateway -f           # live logs
sudo systemctl restart paxwallet-gateway
sudo systemctl disable --now paxwallet-gateway    # stop + disable (uninstall)
```

**Open the backbone port** (Android clients connect to `<server-ip>:4242`):

```bash
sudo ufw allow 4242/tcp
# or: sudo firewall-cmd --permanent --add-port=4242/tcp && sudo firewall-cmd --reload
```

**Data & config** live in `/home/paxwallet/.paxwallet/` (persistent):
`annuncio_config.json`, `wallets/`, RNS identity. Reticulum transport config:
`/home/paxwallet/.reticulum/config`. Edit either file and
`sudo systemctl restart paxwallet-gateway` to apply.

> Manual run (no systemd): `PAX_WALLET_PASSWORD='…' ./paxwallet-en --gateway`.
> The password is read from `PAX_WALLET_PASSWORD` (no TTY prompt);
> `SIGTERM`/`SIGINT` stop the gateway gracefully.

---

## 🛠️ Build from Source

### Linux
```bash
./build_rust_core.sh
./build_wallet.sh
./dist/paxwallet-en interactive
```

### Windows
```powershell
pip install -r requirements.txt
# requires wallet_core.dll
pyinstaller --onefile --console --name paxwallet-en.exe paxwallet_en.py
paxwallet-en.exe interactive
```

---

## 📚 Documentation

- 🌐 [Reticulum Network Stack](https://reticulum.network/)
- 📖 [XRP Ledger](https://xrpl.org/)
- ⭐ [Stellar Network](https://stellar.org/)
- 🔑 [BIP32 — HD Wallets](https://github.com/bitcoin/bips/blob/master/bip-0032.mediawiki)
- 🗝️ [BIP39 — Mnemonic Code](https://github.com/bitcoin/bips/blob/master/bip-0039.mediawiki)

---

## 🗺️ Roadmap

### v0.9.0b (current)
- ✅ Core wallet XRP/XLM functional
- ✅ Reticulum gateway and peer discovery
- ✅ Trustlines and custom tokens
- ✅ Interactive CLI

### v0.9.5 (next)
- 🚧 **TUI** — curses-based interface with menus, tables, live updates
- 🚧 **Reticulum transaction relay** — send/receive without internet
- 🚧 **Multilingual UI** — 🇮🇹 IT · 🇬🇧 EN · 🇷🇺 RU available
- 🚧 **Wallet export/import** — full backup via mnemonic or JSON

### v1.0.0 (stable)
- 🎯 Complete XRP/XLM support (trustlines, tokens, memos, full history)
- 🎯 Stable Reticulum gateway
- 🎯 Better error handling, logging and user feedback
- 🎯 Offline transaction signing

### Future
- 📱 Native mobile client (Android / iOS)
- 🔄 Atomic swaps (trustless XRP/XLM exchange)
- 🤝 Multi-signature wallets
- 🧩 Plugin system for new chains

---

## 🤝 Contributing

Contributions are welcome!

```bash
git clone https://github.com/argo79/pax-wallet.git
cd pax-wallet
git checkout -b feature/your-feature
# make changes
git commit -m "Add your feature"
git push origin feature/your-feature
```

You can open an issue, submit a pull request, suggest features, or improve the documentation/translations.

Before submitting, run the test suite:

```bash
./venv/bin/python -m unittest discover -s tests -v
./venv/bin/python tools/verify_translations.py
cargo test --no-default-features --lib
```

---

## 📜 License

Distributed under the **GNU General Public License v3.0**.

[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

**You are free to:** use, modify and distribute this software for any purpose.

**You must:** keep the source open, share your modifications, include the same license, and preserve attribution.

### Special exception

Individuals and non-profit organizations may use this software for any purpose (including proprietary projects) as long as they do not charge for it. For commercial entities, the GPLv3 terms apply in full.

---

## 💰 Donations

If PAX Wallet is useful to you, consider buying a virtual coffee ☕ — every contribution helps.

| Cryptocurrency | Address |
|----------------|---------|
| **XRP** (Ripple) | `rULcbakdRpXR2jRxq7xKGnKGz8BmN46up4` |
| **ETH** (Ethereum) | `0xd2d85288df96B4162814Ca7492039620371b9D81` |
| **XMR** (Monero) | `87jacZEtYvXcgnvEp7wu45gLwRBYpvwMr3N9dqhNipPWV69XwQX658tS73VEdghLopG1wA4STEdMPcGF8Tc3e18eJyQ4kMA` |

---

## 📧 Contact

- **Email:** arg0netds@gmail.com
- **GitHub:** [https://github.com/argo79/pax-wallet](https://github.com/argo79/pax-wallet)
- **RNS identity:** `04511923b68ae34e0fda5721d82f596f`

---

## 🕊️ About the Name

**PAX** is Latin for **Peace**. In this project it stands for **P**ayment **A**utonomous e**X**change:

- **Autonomous** — you are the only authority over your wealth
- **Exchange** — send, receive and swap value freely
- **Payment** — simple, fast, borderless

---

<p align="center">
  <i>🌍 In a divided world, HOPE is the dream of a better future.<br>
  PAX is the tool to build it — together, freely, humanly.</i>
</p>

<p align="center">
  <strong>PAX Wallet — Peace Through Free Money</strong><br>
  <strong>HOPE Ecosystem — Human Open Payment Ecosystem</strong>
</p>
