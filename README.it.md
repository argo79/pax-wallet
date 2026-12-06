<p align="center">
  <img src="./img/logo.png" alt="PAX Wallet Logo" width="400">
</p>

---

# 🕊️ PAX Wallet

> **Payment Autonomous eXchange — Pace attraverso il denaro libero**

**🌍 Lingue:** [English](README.md) · **Italiano** · [Español](README.es.md) · [Русский](README.ru.md)

[![Version](https://img.shields.io/badge/version-v1.2.0-blue.svg)](https://github.com/argo79/pax-wallet/releases)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://opensource.org/license/gpl-3.0)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Rust](https://img.shields.io/badge/Rust-stable-orange?logo=rust)](https://www.rust-lang.org/)
[![Reticulum](https://img.shields.io/badge/Network-Reticulum-red)](https://github.com/markqvist/Reticulum)

---

## 📖 Panoramica

**PAX Wallet** è un wallet **self-custodial**, gratuito e decentralizzato per pagamenti
peer-to-peer sulla rete mesh **Reticulum**, con supporto nativo per **XRP (XRPL)** e **XLM (Stellar)**.

🕊️ **PAX** in latino significa **Pace** ed è acronimo di **P**ayment **A**utonomous e**X**change.
Fa parte di **HOPE — Human Open Payment Ecosystem**.

- 🌍 Finanza senza confini
- 🔓 Pagamenti permissionless
- 🤝 Networking peer-to-peer
- 🛡️ Chiavi auto-custodite
- 💸 Commissioni quasi nulle

---

## ✨ Caratteristiche principali

- Gestione multi-wallet (XRP / XLM), import da seed/mnemonic.
- Invio/ricezione (anche via Reticulum tramite gateway), trustline e token.
- **Fee stimata + totale mostrati prima dell'invio**, con tetto anti-spike.
- QR: genera, **Condividi** e **Salva** (Galleria).
- Storico con le tipologie (Payment / Check / Escrow / TrustSet / Offer / …).
- Interfaccia multilingua (English, Italiano, Español, Русский).
- App **Android** (Kivy), **GUI** desktop (PySide6) e **CLI**.

<img src="./img/archi-tech.png" alt="PAX Wallet architecture" width="1024">

---

## 📦 Installazione

### Dalla release (consigliato)

Scarica i binari **v1.2.0** dalla pagina [Releases](https://github.com/argo79/pax-wallet/releases/latest):

| File | Piattaforma |
|------|-------------|
| `paxwallet-en` / `paxwallet-it` | CLI Linux (English / Italiano) |
| `paxwallet-gui` | GUI desktop Linux (PySide6) |
| `paxwallet-kivy-android-release.apk` | App Android |

**CLI Linux**
```bash
curl -L -o paxwallet-it \
  https://github.com/argo79/pax-wallet/releases/download/v1.2.0/paxwallet-it
chmod +x paxwallet-it
./paxwallet-it interactive
```

**Android** — installa `paxwallet-kivy-android-release.apk` (consenti "origini sconosciute").

### Dai sorgenti
```bash
python3.12 -m venv venv && source venv/bin/activate
git clone https://github.com/argo79/pax-wallet.git
cd pax-wallet
pip install -r requirements.txt
./build_rust_core.sh   # opzionale: librerie precompilate già incluse
./build_wallet.sh      # produce dist/paxwallet-it, dist/paxwallet-en, dist/paxwallet-gui
```

---

## 🛰️ Gateway in background (VPS / server, systemd)

Il gateway Reticulum gira headless con `--gateway` ed è pensato per **systemd**.
Lo script **`install_gateway.sh`** automatizza tutto: scarica il binario dalla
release (se manca), crea un utente di servizio, scrive le config Reticulum e del
gateway, installa l'unit systemd e avvia il servizio.

**Installazione con un comando (sul server):**
```bash
# 1) scarica l'installer
curl -L -o install_gateway.sh \
  https://raw.githubusercontent.com/argo79/pax-wallet/master/install_gateway.sh
chmod +x install_gateway.sh

# 2) eseguilo (chiede lingua, nome gateway, internet/TOR, password wallet, ...)
sudo ./install_gateway.sh
```

Cosa fa il wizard:
- scarica `paxwallet-en/it` dalla release **v1.2.0** se il binario non c'è (x86_64; su ARM64 compila in un venv);
- crea l'utente `paxwallet` e installa il binario in `/opt/paxwallet`;
- scrive `/home/paxwallet/.paxwallet/annuncio_config.json` (impostazioni gateway);
- scrive `/home/paxwallet/.reticulum/config` con una **`BackboneInterface` server** su TCP `0.0.0.0:4242` (per i client Android remoti);
- salva la password in `/home/paxwallet/.paxwallet.env` (permessi `600`);
- installa e avvia l'unit **`paxwallet-gateway.service`**.

**Gestione del servizio:**
```bash
sudo systemctl status  paxwallet-gateway
sudo journalctl -u paxwallet-gateway -f
sudo systemctl restart paxwallet-gateway
sudo systemctl disable --now paxwallet-gateway
```

**Apri la porta backbone** (i client Android si connettono a `<ip-server>:4242`):
```bash
sudo ufw allow 4242/tcp
# oppure: sudo firewall-cmd --permanent --add-port=4242/tcp && sudo firewall-cmd --reload
```

**Dati e config** in `/home/paxwallet/.paxwallet/` (persistenti): `annuncio_config.json`,
`wallets/`, identità RNS. Config Reticulum: `/home/paxwallet/.reticulum/config`.
Modifica un file e `sudo systemctl restart paxwallet-gateway`.

> Esecuzione manuale (senza systemd): `PAX_WALLET_PASSWORD='…' ./paxwallet-it --gateway`.
> La password è letta da `PAX_WALLET_PASSWORD` (nessun prompt); `SIGTERM`/`SIGINT` fermano il gateway correttamente.

---

## 🌐 Multilingua

- App / CLI: `translations/{en,it,ru}.json` · GUI desktop: `translations/gui/{en,it,es,ru}.json`.
- Selezione lingua: `--lang <codice>` → `PAX_WALLET_LANG` → locale di sistema → fallback.
- Aggiungere una lingua: copia `translations/en.json` in `translations/<codice>.json` e traduci i **valori**.

---

## 🛠️ Comandi utili

```text
paxwallet-it interactive        # menu interattivo (italiano)
paxwallet-it --lang en          # forzare la lingua
paxwallet-it --gateway          # gateway headless (systemd)
```

---

## 📚 Documentazione

- 🌐 [Reticulum](https://reticulum.network/) · 📖 [XRP Ledger](https://xrpl.org/) · ⭐ [Stellar](https://stellar.org/)
- 🔑 [BIP32](https://github.com/bitcoin/bips/blob/master/bip-0032.mediawiki) · 🗝️ [BIP39](https://github.com/bitcoin/bips/blob/master/bip-0039.mediawiki)

---

## 📄 Licenza

GPLv3 — vedi [LICENSE](LICENSE).
