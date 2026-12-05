#!/usr/bin/env bash
# install_gateway.sh — Installa il PAX Wallet Reticulum Gateway come servizio systemd.
#
# Uso:
#   ./install_gateway.sh              # interattivo (chiede i parametri)
#   ./install_gateway.sh --dry-run    # mostra le azioni SENZA modificarle (test)
#   sudo ./install_gateway.sh         # installa (oppure usa sudo automaticamente)
#
# Note:
#  - Il primo avvio headless crea la cassaforte (password) e l'identità RNS usando
#    la variabile PAX_WALLET_PASSWORD: nessuna interazione manuale per il gateway.
#  - I dati finiscono in /home/<utente>/.paxwallet (grazie al fix di paths.py).
#  - Se il binario non è presente viene scaricato dalla release GitHub
#    (paxwallet-it/en, Linux x86_64). NON serve compilare sul server.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------- Modalità dry-run ----------
DRY_RUN=0
for a in "$@"; do
  case "$a" in
    --dry-run|-n) DRY_RUN=1 ;;
    -h|--help) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  esac
done

# ---------- Colori / helper ----------
c_green=$'\033[0;32m'; c_yellow=$'\033[1;33m'; c_red=$'\033[0;31m'; c_blue=$'\033[0;34m'; c_nc=$'\033[0m'
info(){ echo "${c_blue}[*]${c_nc} $*"; }
ok(){ echo "${c_green}[OK]${c_nc} $*"; }
warn(){ echo "${c_yellow}[!]${c_nc} $*"; }
die(){ echo "${c_red}[ERRORE]${c_nc} $*" >&2; exit 1; }

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
  if command -v sudo >/dev/null 2>&1; then SUDO="sudo"; else
    [ "$DRY_RUN" = "1" ] || die "Serve root o sudo installato."
  fi
fi
run_root(){
  if [ "$DRY_RUN" = "1" ]; then info "[dry-run] $*"; return 0; fi
  if [ -n "$SUDO" ]; then $SUDO "$@"; else "$@"; fi
}

ask(){
  local prompt="$1" default="$2" var="$3" ans
  if [ -n "$default" ]; then
    read -r -p "$prompt [$default]: " ans || true
    ans="${ans:-$default}"
  else
    read -r -p "$prompt: " ans || true
  fi
  printf -v "$var" '%s' "$ans"
}

ask_secret(){
  local prompt="$1" var="$2" p1 p2
  while true; do
    read -r -s -p "$prompt: " p1; echo
    read -r -s -p "$prompt (conferma): " p2; echo
    if [ -z "$p1" ]; then warn "La password non può essere vuota."; continue; fi
    if [ "$p1" != "$p2" ]; then warn "Le password non coincidono."; continue; fi
    printf -v "$var" '%s' "$p1"; break
  done
}

# ---------- Raccolta parametri ----------
echo "=================================================="
echo "  PAX Wallet — Installazione Gateway (systemd)"
if [ "$DRY_RUN" = "1" ]; then echo "  *** DRY-RUN: non verrà modificato nulla ***"; fi
echo "=================================================="

ask "Lingua del gateway (it/en)" "it" PAX_LANG
case "$PAX_LANG" in it|en) ;; *) die "Lingua non valida: $PAX_LANG (usa it o en)";; esac

# Architettura (per il download del binario precompilato dalla release)
ARCH_DEFAULT="x86_64"
case "$(uname -m)" in
  aarch64|arm64) ARCH_DEFAULT="arm64" ;;
  *) ARCH_DEFAULT="x86_64" ;;
esac
ask "Architettura del binario (x86_64/arm64)" "$ARCH_DEFAULT" ARCH
case "$ARCH" in x86_64|arm64) ;; *) die "Architettura non valida: $ARCH";; esac

# Release GitHub per il download automatico del binario
PAX_REPO="argo79/pax-wallet"
PAX_RELEASE_TAG="v1.1.1"

ask "Percorso del binario (vuoto = scarica dalla release)" "dist/paxwallet-${PAX_LANG}" BIN_SRC
if [ ! -f "$BIN_SRC" ] && [ -f "$SCRIPT_DIR/$BIN_SRC" ]; then BIN_SRC="$SCRIPT_DIR/$BIN_SRC"; fi
DOWNLOAD_NEEDED=0
if [ ! -f "$BIN_SRC" ]; then DOWNLOAD_NEEDED=1; fi

ask "Directory di installazione" "/opt/paxwallet" INSTALL_DIR
ask "Utente di sistema" "paxwallet" SVC_USER
ask "Nome del gateway" "gateway-VPS" GW_NAME
ask "Internet (on/off)" "on" GW_INET
ask "TOR (on/off)" "off" GW_TOR

case "$GW_INET" in on|off) ;; *) die "internet deve essere on/off";; esac
case "$GW_TOR" in on|off) ;; *) die "TOR deve essere on/off";; esac

ask_secret "Password del wallet" WALLET_PW

SERVICE_NAME="paxwallet-gateway"
UNIT="/etc/systemd/system/${SERVICE_NAME}.service"
BIN_DST="${INSTALL_DIR}/paxwallet-${PAX_LANG}"
USER_HOME="/home/${SVC_USER}"
DATA_DIR="${USER_HOME}/.paxwallet"
CONFIG_FILE="${DATA_DIR}/annuncio_config.json"
ENV_FILE="${USER_HOME}/.paxwallet.env"

echo
info "Lingua      : $PAX_LANG"
info "Arch        : $ARCH"
if [ "$DOWNLOAD_NEEDED" = "1" ]; then
  info "Binario     : (da scaricare) https://github.com/${PAX_REPO}/releases/download/${PAX_RELEASE_TAG}/paxwallet-${PAX_LANG}"
else
  info "Binario     : $BIN_SRC"
fi
info "            -> $BIN_DST"
info "Utente      : $SVC_USER ($USER_HOME)"
info "Gateway     : $GW_NAME  internet=$GW_INET  tor=$GW_TOR"
info "Unit        : $UNIT"
echo
read -r -p "Procedo con l'installazione? [S/n]: " CONF || true
case "${CONF:-s}" in s|S|y|Y|"") ;; *) die "Annullato.";; esac

# ---------- Utente ----------
if id "$SVC_USER" >/dev/null 2>&1; then
  ok "Utente '$SVC_USER' già presente."
else
  info "Creo l'utente di sistema '$SVC_USER'..."
  run_root useradd -r -m -d "$USER_HOME" -s /usr/sbin/nologin "$SVC_USER" \
    || run_root useradd -m -d "$USER_HOME" -s /usr/sbin/nologin "$SVC_USER"
  ok "Utente creato."
fi
if id "$SVC_USER" >/dev/null 2>&1; then
  SVC_GROUP="$(id -gn "$SVC_USER")"
else
  SVC_GROUP="$SVC_USER"
fi

# ---------- Binario (scarica se necessario, poi installa) ----------
if [ "$DOWNLOAD_NEEDED" = "1" ]; then
  URL="https://github.com/${PAX_REPO}/releases/download/${PAX_RELEASE_TAG}/paxwallet-${PAX_LANG}"
  if [ "$ARCH" = "arm64" ]; then
    die "Nessun binario precompilato arm64 nella release. Builda sul server in un venv (python3 -m venv venv && source venv/bin/activate && ./build_wallet.sh), oppure usa una VPS x86_64."
  fi
  if [ "$DRY_RUN" = "1" ]; then
    info "[dry-run] scaricherei: $URL"
  else
    info "Binario non trovato, scarico: $URL"
    DL_DIR="$(mktemp -d)"
    if command -v curl >/dev/null 2>&1; then
      curl -fL --retry 3 -o "$DL_DIR/paxwallet-${PAX_LANG}" "$URL" || die "Download fallito: $URL"
    elif command -v wget >/dev/null 2>&1; then
      wget -O "$DL_DIR/paxwallet-${PAX_LANG}" "$URL" || die "Download fallito: $URL"
    else
      die "Serve curl o wget per scaricare il binario."
    fi
    chmod +x "$DL_DIR/paxwallet-${PAX_LANG}"
    BIN_SRC="$DL_DIR/paxwallet-${PAX_LANG}"
    ok "Scaricato: $BIN_SRC"
  fi
fi

info "Installo il binario in $INSTALL_DIR ..."
run_root install -Dm755 "$BIN_SRC" "$BIN_DST"
ok "Binario: $BIN_DST"

# ---------- Cartella dati + config ----------
info "Preparo la cartella dati: $DATA_DIR"
run_root install -d -o "$SVC_USER" -g "$SVC_GROUP" -m 700 "$DATA_DIR"

if [ -e "$CONFIG_FILE" ]; then
  warn "Config già esistente, NON la sovrascrivo: $CONFIG_FILE"
else
  TMP_CFG="$(mktemp)"
  cat > "$TMP_CFG" <<JSON
{
    "gateway": {
        "name": "${GW_NAME}",
        "announce_interval": 120,
        "internet": "${GW_INET}",
        "use_tor": "${GW_TOR}",
        "tor_socks_port": 9050,
        "tor_timeout_seconds": 30,
        "ledger_check_interval": 1800,
        "ledger_timeout_seconds": 4,
        "query_interval": 3600,
        "max_peers_to_query": 10,
        "max_hops_for_query": 7,
        "query_timeout_seconds": 15,
        "discover_since_seconds": 86400
    },
    "wallet": {
        "name": "wallet",
        "announce_interval": 1800,
        "discover_since_seconds": 86400
    },
    "sync": {
        "peers_per_cycle": 2,
        "timeout_seconds": 5
    },
    "background": false
}
JSON
  run_root install -m 600 -o "$SVC_USER" -g "$SVC_GROUP" "$TMP_CFG" "$CONFIG_FILE"
  rm -f "$TMP_CFG"
  ok "Config creata: $CONFIG_FILE"
fi

# ---------- Password (env file) ----------
info "Salvo la password in $ENV_FILE (permessi 600) ..."
TMP_ENV="$(mktemp)"
( umask 077; printf 'PAX_WALLET_PASSWORD=%s\n' "$WALLET_PW" > "$TMP_ENV" )
run_root install -m 600 -o "$SVC_USER" -g "$SVC_GROUP" "$TMP_ENV" "$ENV_FILE"
rm -f "$TMP_ENV"
ok "Password salvata (non verrà mostrata)."

# ---------- Unit systemd ----------
info "Scrivo l'unit systemd: $UNIT"
TMP_UNIT="$(mktemp)"
cat > "$TMP_UNIT" <<UNIT
[Unit]
Description=PAX Wallet Reticulum Gateway (${GW_NAME})
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${SVC_USER}
Group=${SVC_GROUP}
EnvironmentFile=${ENV_FILE}
ExecStart=${BIN_DST} --lang ${PAX_LANG} --gateway
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT
run_root install -m 644 "$TMP_UNIT" "$UNIT"
rm -f "$TMP_UNIT"

# ---------- Abilita e avvia ----------
info "systemctl daemon-reload + enable --now ..."
run_root systemctl daemon-reload
run_root systemctl enable "$SERVICE_NAME" >/dev/null 2>&1 || true
run_root systemctl restart "$SERVICE_NAME"

if [ "$DRY_RUN" != "1" ]; then
  sleep 2
  echo
  if run_root systemctl is-active --quiet "$SERVICE_NAME"; then
    ok "Servizio ATTIVO."
  else
    warn "Servizio NON attivo: controlla i log (sotto)."
  fi
fi

# ---------- Riepilogo ----------
echo
echo "=================================================="
echo "${c_green}Installazione completata.${c_nc}"
echo "=================================================="
SU="${SUDO:+$SUDO }"
cat <<EOF

  Stato:    ${SU}systemctl status ${SERVICE_NAME}
  Log:      ${SU}journalctl -u ${SERVICE_NAME} -f
  Riavvio:  ${SU}systemctl restart ${SERVICE_NAME}
  Stop:     ${SU}systemctl stop ${SERVICE_NAME}
  Disinst.: ${SU}systemctl disable --now ${SERVICE_NAME}

  Dati:     ${DATA_DIR}
  Config:   ${CONFIG_FILE}
  Password: ${ENV_FILE} (chmod 600)
  Binario:  ${BIN_DST}

  Per cambiare nome/internet/TOR: modifica ${CONFIG_FILE} e riavvia il servizio.
EOF
