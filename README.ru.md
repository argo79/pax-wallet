<p align="center">
  <img src="./img/logo.png" alt="PAX Wallet Logo" width="400">
</p>

---

# 🕊️ PAX Wallet

> **Payment Autonomous eXchange — Мир через свободные деньги**

**🌍 Языки:** [English](README.md) · [Italiano](README.it.md) · [Español](README.es.md) · **Русский** · *[добавить язык](#добавление-нового-языка)*

[![Version](https://img.shields.io/badge/version-v1.2.0-blue.svg)](https://github.com/argo79/pax-wallet/releases)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://opensource.org/license/gpl-3.0)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Rust](https://img.shields.io/badge/Rust-stable-orange?logo=rust)](https://www.rust-lang.org/)
[![Reticulum](https://img.shields.io/badge/Network-Reticulum-red)](https://github.com/markqvist/Reticulum)

---

## 📖 Обзор

**PAX Wallet** — это свободный, децентрализованный кошелёк с **самостоятельным хранением ключей** (self-custodial) для P2P-платежей через ячеистую сеть **Reticulum**, с нативной поддержкой **XRP (XRPL)** и **XLM (Stellar)**.

🕊️ **PAX** — латинское слово «Мир»; также расшифровывается как **P**ayment **A**utonomous e**X**change.

Часть экосистемы **HOPE — Human Open Payment Ecosystem**:

- 🌍 Финансы без границ
- 🔓 Платежи без разрешений
- 🤝 Одноранговая сеть (P2P)
- 🛡️ Ключи только у вас
- 💸 Почти нулевые комиссии

<img src="./img/archi-tech.png" alt="Архитектура PAX Wallet" width="1024">

---

## 🧭 Философия дизайна

PAX Wallet следует строгому разделению ответственности. У каждого слоя одна задача и одно направление зависимостей:

| Слой | Язык | Ответственность |
|------|------|-----------------|
| **Ядро** | Rust (`src/keys.rs`, `src/sign.rs`, `src/crypto.rs`) | Деривация ключей (BIP32/BIP39), кодирование адресов, подпись транзакций, шифрование AES-256-GCM |
| **Оркестрация** | Python (`wallet_backend.py`, `wallet_manager.py`) | Жизненный цикл кошелька, сеть, Reticulum, хранение, i18n |
| **Крипто-адаптеры** | Python (`commands/base.py`, `commands/*_adapter.py`) | Один адаптер на блокчейн за общим интерфейсом + реестр |
| **Интерфейсы** | Python (`paxwallet.py`, GUI, Android) | CLI / TUI / GUI |

**Правило:** *Rust отвечает за криптографию и подпись; Python — за сеть, оркестрацию и интерфейс.*

Подробнее — в разделе [Архитектура крипто-адаптеров](#-архитектура-крипто-адаптеров).

---

## 🌐 Многоязычность

В проекте **два независимых** уровня локализации, оба легко расширяются:

### 1. Интерфейс и сообщения приложения — JSON на каждый язык

```text
translations/
├── en.json   # English
├── it.json   # Italiano
└── ru.json   # Русский
```

### Графический интерфейс — JSON на каждый язык

```text
translations/gui/
├── en.json   # English
├── it.json   # Italiano
├── es.json   # Español
└── ru.json   # Русский
```

Графический интерфейс (`ui/translations.py`) загружает эти файлы — тот же принцип «одна язык — один JSON».

- Выбор языка: `--lang <код>` → переменная `PAX_WALLET_LANG` → локаль системы → по умолчанию `it`.
- Отсутствующие ключи берутся из языка по умолчанию, затем выводится сам ключ — неполный файл не ломает приложение.
- **Добавить язык:** скопируйте `translations/en.json` в `translations/<код>.json`, переведите **значения**, сохраните **ключи** и плейсхолдеры (`{name}`) без изменений. Код менять не нужно.

### 2. Документация — один файл на язык

```text
README.md        # English (по умолчанию, его показывает GitHub)
README.ru.md     # Русский
README.<код>.md  # ваш язык
```

### Добавление нового языка

1. **Приложение:** добавьте `translations/<код>.json` (те же ключи, что в `en.json`).
2. **Документация:** скопируйте `README.md` в `README.<код>.md` и переведите.
3. Добавьте ссылку в строку **Языки** вверху каждого README.

Проверка переводов интерфейса в любой момент:

```bash
./venv/bin/python tools/verify_translations.py
```

---

## 🔧 Технические характеристики

| Компонент | Технология |
|-----------|------------|
| **Ядро** | Rust (`wallet_core.so` / `wallet_core.dll`) |
| **Оркестрация** | Python 3.11+ |
| **Сеть** | Reticulum (RNS) |
| **Хранение** | SQLite3 + зашифрованные JSON-кошельки |
| **Криптография** | secp256k1 (ECDSA), Ed25519, SHA-256/512, Base58, BIP32, BIP39, AES-256-GCM |
| **Поддержка XRP** | `xrpl-py` |
| **Поддержка XLM** | `stellar-sdk` |

---

## 🧩 Архитектура крипто-адаптеров

Каждый поддерживаемый блокчейн реализован как **адаптер** за общим интерфейсом и зарегистрирован в реестре. Благодаря этому бэкенд не зависит от конкретной сети.

```text
paxwallet / GUI / Android
        │
        ▼
wallet_backend.py          # оркестратор (сессия, пароль, сеть, Reticulum)
        │  self._get_adapter()  ->  get_adapter(crypto_type)
        ▼
commands/base.py           # CryptoAdapter (интерфейс) + CRYPTO_ADAPTERS (реестр)
        ├── commands/xrp_adapter.py   @register_adapter("XRP")
        └── commands/xlm_adapter.py   @register_adapter("XLM")
                 │
                 ▼
        wallet_manager.py  ->  crypto_signing / Rust core
```

### Интерфейс `CryptoAdapter`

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

### Добавление нового блокчейна (пример: BTC)

1. Создайте `commands/btc_adapter.py`:

```python
from commands.base import CryptoAdapter, register_adapter

@register_adapter("BTC")
class BtcAdapter(CryptoAdapter):
    crypto_type = "BTC"
    def get_balance(self, refresh=True): ...
    # ... реализуйте остальные методы интерфейса ...
```

2. Импортируйте его в `commands/__init__.py`:

```python
from .btc_adapter import BtcAdapter
```

3. Готово. Бэкенд маршрутизирует автоматически через `get_adapter(crypto_type)` — **изменения в бэкенде не нужны**.

Тесты находятся в `tests/` (unittest):

```bash
./venv/bin/python -m unittest discover -s tests -v
```

---

## 🛡️ Безопасность и криптография

### Ядро на Rust

- ✅ Безопасная работа с памятью (модель владения, без GC)
- ✅ Типовая безопасность на этапе компиляции
- ✅ Высокопроизводительные криптографические операции
- ✅ Безопасные привязки к Python через FFI (`pyo3`)
- ✅ Приоритет Rust с **Python-резервом**, если бинарник для платформы ещё не пересобран

### Криптографические стандарты

| Стандарт | Назначение |
|----------|-----------|
| **BIP39** | Восстановление по мнемонике из 12/24 слов |
| **BIP32** | Иерархическая деривация (`m/44'/144'/...` XRP, `m/44'/148'/...` XLM) |
| **secp256k1 / ECDSA** | Подписи XRP (детерминированный nonce RFC6979) |
| **Ed25519** | Подписи XLM |
| **SHA-256 / SHA-512** | Хеширование |
| **Base58 / StrKey** | Кодирование адресов (XRP / Stellar) |
| **AES-256-GCM + PBKDF2** | Шифрование хранилища кошельков |

### Усиление безопасности

- 🔐 Деривация ключей, генерация адресов и подпись транзакций выполняются в **ядре на Rust**.
- 🔐 **Мнемоника никогда не хранится в открытом виде** в локальной БД Rust.
- 🔐 Проверка пароля **криптографическая** (пробное расшифрование), без сравнения открытым текстом.
- 🔐 Детерминированные подписи (RFC6979) — повторное использование nonce исключено.
- 🔐 Транзакции могут передаваться через Reticulum; шлюзы никогда не хранят средства.

---

## 🚀 Возможности

<img src="./img/mappa-generale.png" alt="Сценарий PAX Wallet" width="1024">

### Управление кошельками

| Возможность | Статус |
|-------------|--------|
| Создание HD-кошелька | ✅ |
| Импорт (BIP39 / приватный ключ / Stellar seed / номера Xaman) | ✅ |
| Поддержка нескольких кошельков | ✅ |
| Деривация дочерних адресов (XRP) | ✅ |
| Проверка баланса | ✅ |
| Шифрование и резервное копирование | ✅ |

### Транзакции

| Возможность | Статус |
|-------------|--------|
| Отправка XRP | ✅ |
| Отправка XLM | ✅ |
| Перевод токенов | ✅ |
| Trustlines | ✅ |
| Памятки (memo) | ✅ |
| История транзакций | ✅ |
| Мультиподпись | 🚧 В планах |
| Холодная подпись | 🚧 В планах |

### Интеграция с Reticulum

| Возможность | Статус |
|-------------|--------|
| Режим шлюза | ✅ |
| Обнаружение пиров | ✅ |
| Метрики шлюзов | ✅ |
| Маршрутизация в ячеистой сети | ✅ |
| Офлайн store & forward | ✅ |

---

## 📥 Поддерживаемые форматы импорта

**🌱 Мнемоника BIP39 (12/24 слова)**
```text
abandon abandon abandon abandon abandon abandon
abandon abandon abandon abandon abandon about
```

**🔑 Приватный ключ XRP**
```text
E4A1F8B3C29D6E7F80123456789ABCDEF0123456789ABCDEF0123456789ABCD
```

**⭐ Приватный ключ Stellar (StrKey)**
```text
SA4KQ7M9X2Y5N8P3R6T1V4W7Z0B2C5D8E1F4G7H0J3K6L9M2N5P8Q1R4T7V
```

**📱 Числовой бэкап Xaman**
```text
123456-654321-987654-112233-445566-778899-123456-654321
```

> ⚠️ Все значения выше — **только примеры** и не дают доступа ни к одному реальному кошельку.

---

## 🏗️ Архитектура

```mermaid
flowchart TB
    UI[Python CLI / TUI / GUI / Android] --> BE[wallet_backend.py<br/>оркестрация]
    BE -->|get_adapter crypto_type| REG[commands/base.py<br/>CryptoAdapter + реестр]
    REG --> XRP[commands/xrp_adapter.py]
    REG --> XLM[commands/xlm_adapter.py]
    REG -. будущее .-> BTC[commands/btc_adapter.py]
    XRP --> MGR[wallet_manager.py]
    XLM --> MGR
    MGR --> CORE[Rust ядро<br/>ключи / подпись / крипто]
    MGR --> NET[сети XRP / Stellar]
    BE --> RET[Reticulum]
```

---

## 📦 Установка

### Из релиза (рекомендуется)

Скачайте последние бинарники (**v1.2.0**) со страницы
[Releases](https://github.com/argo79/pax-wallet/releases/latest):

| Файл | Платформа |
|------|-----------|
| `paxwallet-en` / `paxwallet-it` | Linux CLI (English / Italiano) |
| `paxwallet-gui` | Linux GUI (PySide6) |
| `paxwallet-kivy-android-release.apk` | Android |

**Linux CLI**
```bash
curl -L -o paxwallet-en \
  https://github.com/argo79/pax-wallet/releases/download/v1.2.0/paxwallet-en
chmod +x paxwallet-en
./paxwallet-en interactive
```

**Android** — установите `paxwallet-kivy-android-release.apk`
(разрешите установку из неизвестных источников).

**Windows** — соберите `paxwallet-en.exe` через `build_windows.ps1` (нужен `wallet_core.dll`):
```powershell
paxwallet-en.exe interactive
```

### Из исходников

```bash
python3.12 -m venv venv
source venv/bin/activate
git clone https://github.com/argo79/pax-wallet.git
cd pax-wallet
pip install -r requirements.txt
```

При проблемах с криптографическими библиотеками / coincurve:
```bash
pip install coincurve==19.0.0
```

Сборка ядра на Rust (необязательно — готовые библиотеки включены):
```bash
./build_rust_core.sh   # создаёт lib/libwallet_core_linux.so и wallet_core.so
```

Сборка исполняемых файлов:
```bash
./build_wallet.sh      # создаёт dist/paxwallet-en и dist/paxwallet-it
```

Запуск:
```bash
python3 paxwallet_en.py interactive   # или paxwallet_it.py
./venv/bin/python paxwallet.py --lang en interactive
```

### Зависимости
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

## 🖥️ Команды CLI

```text
interactive                         интерактивное меню
create --name NAME                  создать новый кошелёк
import --seed SEED                  импортировать кошелёк из seed
balance                             показать баланс
address                             показать адрес
send --to ADDR --amount X           отправить платёж
history                             история транзакций
info                                данные кошелька
list-wallets                        список кошельков
switch NAME                         переключить активный кошелёк
trustlines                          показать trustlines (XRP)
trustline-set ASSET ISSUER          создать trustline
trustline-remove ASSET              удалить trustline
send-token --token TOKEN            отправить токен
```

Флаг языка:
```bash
paxwallet.py --lang en interactive
paxwallet.py --lang it interactive
```

### Команды Reticulum (в интерактивном режиме)

```text
Status                 статус шлюза
Avvia gateway          запустить режим шлюза
Ferma gateway          остановить режим шлюза
Scopri gateway         обнаружить шлюзы в сети
Scopri wallet          обнаружить кошельки в сети
Peer metriche          таблица метрик пиров
Miglior gateway        найти лучший шлюз для актива
Richiedi info gateway  запросить информацию о шлюзе
Invia transazione      отправить транзакцию через Reticulum
```

### 🛰️ Шлюз в фоне (VPS / сервер, systemd)

Шлюз Reticulum работает без меню (флаг `--gateway`) и управляется через
**systemd**. Установщик **`install_gateway.sh`** делает всё сам: скачивает
бинарник из релиза (если его нет), создаёт сервисного пользователя, пишет
конфиги Reticulum и шлюза, ставит unit systemd и запускает сервис.

**Установка одной командой на сервере:**
```bash
# 1) получить установщик
curl -L -o install_gateway.sh \
  https://raw.githubusercontent.com/argo79/pax-wallet/master/install_gateway.sh
chmod +x install_gateway.sh

# 2) запустить (спросит язык, имя шлюза, internet/TOR, пароль кошелька, ...)
sudo ./install_gateway.sh
```

Что делает мастер:
- скачивает `paxwallet-en` / `paxwallet-it` из релиза **v1.2.0**, если бинарника нет
  (x86_64; на ARM64 соберите локально в venv);
- создаёт пользователя `paxwallet`, ставит бинарник в `/opt/paxwallet`;
- пишет `/home/paxwallet/.paxwallet/annuncio_config.json` (настройки шлюза);
- пишет `/home/paxwallet/.reticulum/config` с **`BackboneInterface`-сервером**
  на TCP `0.0.0.0:4242` — чтобы подключались удалённые клиенты Android;
- сохраняет пароль в `/home/paxwallet/.paxwallet.env` (права `600`);
- ставит и запускает unit **`paxwallet-gateway.service`**.

**Управление сервисом:**
```bash
sudo systemctl status  paxwallet-gateway
sudo journalctl -u paxwallet-gateway -f
sudo systemctl restart paxwallet-gateway
sudo systemctl disable --now paxwallet-gateway
```

**Откройте порт backbone** (клиенты Android подключаются к `<server-ip>:4242`):
```bash
sudo ufw allow 4242/tcp
# или: sudo firewall-cmd --permanent --add-port=4242/tcp && sudo firewall-cmd --reload
```

**Данные и конфиг** — в `/home/paxwallet/.paxwallet/` (постоянно):
`annuncio_config.json`, `wallets/`, идентичность RNS. Конфиг Reticulum:
`/home/paxwallet/.reticulum/config`. Меняйте файл и делайте
`sudo systemctl restart paxwallet-gateway`.

> Ручной запуск (без systemd): `PAX_WALLET_PASSWORD='…' ./paxwallet-en --gateway`.
> Пароль берётся из `PAX_WALLET_PASSWORD` (без TTY); `SIGTERM`/`SIGINT` корректно
> останавливают шлюз.

---

## 🛠️ Сборка из исходников

### Linux
```bash
./build_rust_core.sh
./build_wallet.sh
./dist/paxwallet-en interactive
```

### Windows
```powershell
pip install -r requirements.txt
# требуется wallet_core.dll
pyinstaller --onefile --console --name paxwallet-en.exe paxwallet_en.py
paxwallet-en.exe interactive
```

---

## 📚 Документация

- 🌐 [Reticulum Network Stack](https://reticulum.network/)
- 📖 [XRP Ledger](https://xrpl.org/)
- ⭐ [Stellar Network](https://stellar.org/)
- 🔑 [BIP32 — HD-кошельки](https://github.com/bitcoin/bips/blob/master/bip-0032.mediawiki)
- 🗝️ [BIP39 — Мнемоника](https://github.com/bitcoin/bips/blob/master/bip-0039.mediawiki)

---

## 🗺️ План развития

### v0.9.0b (текущая)
- ✅ Ядро кошелька XRP/XLM работает
- ✅ Шлюз Reticulum и обнаружение пиров
- ✅ Trustlines и пользовательские токены
- ✅ Интерактивный CLI

### v0.9.5 (следующая)
- 🚧 **TUI** — интерфейс на curses с меню, таблицами и обновлением в реальном времени
- 🚧 **Передача транзакций через Reticulum** — без интернета
- 🚧 **Многоязычный интерфейс** — 🇮🇹 IT · 🇬🇧 EN · 🇷🇺 RU доступны
- 🚧 **Экспорт/импорт кошелька** — полное резервное копирование (мнемоника или JSON)

### v1.0.0 (стабильная)
- 🎯 Полная поддержка XRP/XLM (trustlines, токены, memo, история)
- 🎯 Стабильный шлюз Reticulum
- 🎯 Улучшенная обработка ошибок, логирование и обратная связь
- 🎯 Офлайн-подпись транзакций

### Будущее
- 📱 Нативные мобильные клиенты (Android / iOS)
- 🔄 Атомарные свопы (обмен XRP/XLM без доверия)
- 🤝 Кошельки с мультиподписью
- 🧩 Система плагинов для новых сетей

---

## 🤝 Вклад в проект

Вклад приветствуется!

```bash
git clone https://github.com/argo79/pax-wallet.git
cd pax-wallet
git checkout -b feature/your-feature
# внесите изменения
git commit -m "Add your feature"
git push origin feature/your-feature
```

Можно открыть issue, отправить pull request, предложить новые функции или улучшить документацию/переводы.

Перед отправкой запустите тесты:

```bash
./venv/bin/python -m unittest discover -s tests -v
./venv/bin/python tools/verify_translations.py
cargo test --no-default-features --lib
```

---

## 📜 Лицензия

Распространяется под **GNU General Public License v3.0**.

[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

**Вы вправе:** использовать, изменять и распространять это ПО для любых целей.

**Вы обязаны:** сохранять открытый исходный код, делиться изменениями, включать ту же лицензию и сохранять указание авторства.

### Особое исключение

Физические лица и некоммерческие организации могут использовать это ПО для любых целей (включая проприетарные проекты), если они не берут за него плату. Для коммерческих организаций условия GPLv3 применяются в полном объёме.

---

## 💰 Пожертвования

Если PAX Wallet вам полезен, угостите автора виртуальным кофе ☕ — любой вклад помогает.

| Криптовалюта | Адрес |
|--------------|-------|
| **XRP** (Ripple) | `rULcbakdRpXR2jRxq7xKGnKGz8BmN46up4` |
| **ETH** (Ethereum) | `0xd2d85288df96B4162814Ca7492039620371b9D81` |
| **XMR** (Monero) | `87jacZEtYvXcgnvEp7wu45gLwRBYpvwMr3N9dqhNipPWV69XwQX658tS73VEdghLopG1wA4STEdMPcGF8Tc3e18eJyQ4kMA` |

---

## 📧 Контакты

- **Email:** arg0netds@gmail.com
- **GitHub:** [https://github.com/argo79/pax-wallet](https://github.com/argo79/pax-wallet)
- **RNS identity:** `04511923b68ae34e0fda5721d82f596f`

---

## 🕊️ О названии

**PAX** — латинское слово «Мир». В проекте также расшифровывается как **P**ayment **A**utonomous e**X**change:

- **Autonomous** — только вы распоряжаетесь своим капиталом
- **Exchange** — свободно отправляйте, получайте и обменивайте стоимость
- **Payment** — просто, быстро, без границ

---

<p align="center">
  <i>🌍 В разделённом мире HOPE — это мечта о лучшем будущем.<br>
  PAX — инструмент, чтобы его построить — вместе, свободно, по-человечески.</i>
</p>

<p align="center">
  <strong>PAX Wallet — Мир через свободные деньги</strong><br>
  <strong>HOPE Ecosystem — Human Open Payment Ecosystem</strong>
</p>
