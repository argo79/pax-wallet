<p align="center">
  <img src="./img/logo.png" alt="PAX Wallet Logo" width="400">
</p>

---

# 🕊️ PAX Wallet

> **Payment Autonomous eXchange — Paz a través del dinero libre**

**🌍 Idiomas:** [English](README.md) · [Italiano](README.it.md) · **Español** · [Русский](README.ru.md)

[![Version](https://img.shields.io/badge/version-v1.2.0-blue.svg)](https://github.com/argo79/pax-wallet/releases)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://opensource.org/license/gpl-3.0)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Rust](https://img.shields.io/badge/Rust-stable-orange?logo=rust)](https://www.rust-lang.org/)
[![Reticulum](https://img.shields.io/badge/Network-Reticulum-red)](https://github.com/markqvist/Reticulum)

---

## 📖 Visión general

**PAX Wallet** es una cartera **auto-custodiada**, gratuita y descentralizada para pagos
peer-to-peer sobre la red mesh **Reticulum**, con soporte nativo de **XRP (XRPL)** y **XLM (Stellar)**.

🕊️ **PAX** en latín significa **Paz** y es el acrónimo de **P**ayment **A**utonomous e**X**change.
Forma parte de **HOPE — Human Open Payment Ecosystem**.

- 🌍 Finanzas sin fronteras
- 🔓 Pagos sin permisos
- 🤝 Red peer-to-peer
- 🛡️ Claves auto-custodiadas
- 💸 Comisiones casi nulas

---

## ✨ Características

- Gestión multi-cartera (XRP / XLM), importación desde seed/mnemonic.
- Envío/recepción (también vía Reticulum mediante gateway), trustlines y tokens.
- **Comisión estimada + total mostrados antes de enviar**, con tope anti-picos.
- QR: generar, **Compartir** y **Guardar** (Galería).
- Historial con los tipos (Payment / Check / Escrow / TrustSet / Offer / …).
- Interfaz multilingüe (English, Italiano, Español, Русский).
- App **Android** (Kivy), **GUI** de escritorio (PySide6) y **CLI**.

<img src="./img/archi-tech.png" alt="PAX Wallet architecture" width="1024">

---

## 📦 Instalación

### Desde la release (recomendado)

Descarga los binarios **v1.2.0** desde la página [Releases](https://github.com/argo79/pax-wallet/releases/latest):

| Archivo | Plataforma |
|---------|------------|
| `paxwallet-en` / `paxwallet-it` | CLI Linux (English / Italiano) |
| `paxwallet-gui` | GUI de escritorio Linux (PySide6) |
| `paxwallet-kivy-android-release.apk` | App Android |

**CLI Linux**
```bash
curl -L -o paxwallet-en \
  https://github.com/argo79/pax-wallet/releases/download/v1.2.0/paxwallet-en
chmod +x paxwallet-en
./paxwallet-en interactive
```

**Android** — instala `paxwallet-kivy-android-release.apk` (permite "orígenes desconocidos").

### Desde el código fuente
```bash
python3.12 -m venv venv && source venv/bin/activate
git clone https://github.com/argo79/pax-wallet.git
cd pax-wallet
pip install -r requirements.txt
./build_rust_core.sh   # opcional: bibliotecas precompiladas incluidas
./build_wallet.sh      # genera dist/paxwallet-en, dist/paxwallet-it, dist/paxwallet-gui
```

---

## 🛰️ Gateway en segundo plano (VPS / servidor, systemd)

El gateway Reticulum se ejecuta sin menú con `--gateway` y está pensado para **systemd**.
El script **`install_gateway.sh`** automatiza todo: descarga el binario de la release
(si falta), crea un usuario de servicio, escribe las configs de Reticulum y del
gateway, instala la unit de systemd y arranca el servicio.

**Instalación en un solo comando (en el servidor):**
```bash
# 1) descarga el instalador
curl -L -o install_gateway.sh \
  https://raw.githubusercontent.com/argo79/pax-wallet/master/install_gateway.sh
chmod +x install_gateway.sh

# 2) ejecútalo (pide idioma, nombre del gateway, internet/TOR, contraseña, ...)
sudo ./install_gateway.sh
```

Qué hace el asistente:
- descarga `paxwallet-en/it` de la release **v1.2.0** si el binario no existe (x86_64; en ARM64 compila en un venv);
- crea el usuario `paxwallet` e instala el binario en `/opt/paxwallet`;
- escribe `/home/paxwallet/.paxwallet/annuncio_config.json` (ajustes del gateway);
- escribe `/home/paxwallet/.reticulum/config` con una **`BackboneInterface` servidor** en TCP `0.0.0.0:4242` (para clientes Android remotos);
- guarda la contraseña en `/home/paxwallet/.paxwallet.env` (permisos `600`);
- instala y arranca la unit **`paxwallet-gateway.service`**.

**Gestión del servicio:**
```bash
sudo systemctl status  paxwallet-gateway
sudo journalctl -u paxwallet-gateway -f
sudo systemctl restart paxwallet-gateway
sudo systemctl disable --now paxwallet-gateway
```

**Abre el puerto del backbone** (los clientes Android se conectan a `<ip-servidor>:4242`):
```bash
sudo ufw allow 4242/tcp
# o: sudo firewall-cmd --permanent --add-port=4242/tcp && sudo firewall-cmd --reload
```

**Datos y config** en `/home/paxwallet/.paxwallet/` (persistentes): `annuncio_config.json`,
`wallets/`, identidad RNS. Config de Reticulum: `/home/paxwallet/.reticulum/config`.
Edita un archivo y `sudo systemctl restart paxwallet-gateway`.

> Ejecución manual (sin systemd): `PAX_WALLET_PASSWORD='…' ./paxwallet-en --gateway`.
> La contraseña se lee de `PAX_WALLET_PASSWORD` (sin prompt); `SIGTERM`/`SIGINT` detienen el gateway correctamente.

---

## 🌐 Multilingüe

- App / CLI: `translations/{en,it,ru}.json` · GUI de escritorio: `translations/gui/{en,it,es,ru}.json`.
- Selección de idioma: `--lang <código>` → `PAX_WALLET_LANG` → locale del sistema → fallback.
- Añadir un idioma: copia `translations/en.json` a `translations/<código>.json` y traduce los **valores**.

---

## 🛠️ Comandos útiles

```text
paxwallet-en interactive        # menú interactivo (inglés)
paxwallet-en --lang es          # forzar idioma
paxwallet-en --gateway          # gateway headless (systemd)
```

---

## 📚 Documentación

- 🌐 [Reticulum](https://reticulum.network/) · 📖 [XRP Ledger](https://xrpl.org/) · ⭐ [Stellar](https://stellar.org/)
- 🔑 [BIP32](https://github.com/bitcoin/bips/blob/master/bip-0032.mediawiki) · 🗝️ [BIP39](https://github.com/bitcoin/bips/blob/master/bip-0039.mediawiki)

---

## 📄 Licencia

GPLv3 — ver [LICENSE](LICENSE).
