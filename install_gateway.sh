#!/usr/bin/env bash
# install_gateway.sh — Install the PAX Wallet Reticulum Gateway as a systemd service.
#
# Usage:
#   ./install_gateway.sh              # interactive (asks for the parameters)
#   ./install_gateway.sh --dry-run    # show actions WITHOUT changing anything (test)
#   sudo ./install_gateway.sh         # install (or uses sudo automatically)
#
# Notes:
#  - The first headless start creates the vault (password) and the RNS identity using
#    the PAX_WALLET_PASSWORD variable: no manual interaction for the gateway.
#  - Data is stored in /home/<user>/.paxwallet (thanks to the paths.py fix).
#  - If the binary is not present it is downloaded from the GitHub release
#    (paxwallet-it/en, Linux x86_64). NO need to build on the server.
#  - A Reticulum BackboneInterface SERVER is written to ~/.reticulum/config so
#    remote Android clients (BackboneClientInterface) can connect over the internet.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------- Dry-run mode ----------
DRY_RUN=0
for a in "$@"; do
  case "$a" in
    --dry-run|-n) DRY_RUN=1 ;;
    -h|--help) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  esac
done

# ---------- Colors / helpers ----------
c_green=$'\033[0;32m'; c_yellow=$'\033[1;33m'; c_red=$'\033[0;31m'; c_blue=$'\033[0;34m'; c_nc=$'\033[0m'
info(){ echo "${c_blue}[*]${c_nc} $*"; }
ok(){ echo "${c_green}[OK]${c_nc} $*"; }
warn(){ echo "${c_yellow}[!]${c_nc} $*"; }
die(){ echo "${c_red}[ERRORE]${c_nc} $*" >&2; exit 1; }

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
  if command -v sudo >/dev/null 2>&1; then SUDO="sudo"; else
    [ "$DRY_RUN" = "1" ] || die "Root or sudo is required."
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
    read -r -s -p "$prompt (confirm): " p2; echo
    if [ -z "$p1" ]; then warn "Password cannot be empty."; continue; fi
    if [ "$p1" != "$p2" ]; then warn "Passwords do not match."; continue; fi
    printf -v "$var" '%s' "$p1"; break
  done
}

# ---------- Collect parameters ----------
echo "=================================================="
echo "  PAX Wallet — Gateway installer (systemd)"
if [ "$DRY_RUN" = "1" ]; then echo "  *** DRY-RUN: nothing will be changed ***"; fi
echo "=================================================="

ask "Gateway language (it/en)" "it" PAX_LANG
case "$PAX_LANG" in it|en) ;; *) die "Invalid language: $PAX_LANG (use it or en)";; esac

# Architecture (for downloading the prebuilt binary from the release)
ARCH_DEFAULT="x86_64"
case "$(uname -m)" in
  aarch64|arm64) ARCH_DEFAULT="arm64" ;;
  *) ARCH_DEFAULT="x86_64" ;;
esac
ask "Binary architecture (x86_64/arm64)" "$ARCH_DEFAULT" ARCH
case "$ARCH" in x86_64|arm64) ;; *) die "Invalid architecture: $ARCH";; esac

# GitHub release for automatic binary download
PAX_REPO="argo79/pax-wallet"
PAX_RELEASE_TAG="v1.1.1"

ask "Binary path (empty = download from the release)" "dist/paxwallet-${PAX_LANG}" BIN_SRC
if [ ! -f "$BIN_SRC" ] && [ -f "$SCRIPT_DIR/$BIN_SRC" ]; then BIN_SRC="$SCRIPT_DIR/$BIN_SRC"; fi
DOWNLOAD_NEEDED=0
if [ ! -f "$BIN_SRC" ]; then DOWNLOAD_NEEDED=1; fi

ask "Install directory" "/opt/paxwallet" INSTALL_DIR
ask "System user" "paxwallet" SVC_USER
ask "Gateway name" "gateway-VPS" GW_NAME
ask "Internet (on/off)" "on" GW_INET
ask "TOR (on/off)" "off" GW_TOR
ask "Reticulum backbone listen port" "4242" BACKBONE_PORT

case "$GW_INET" in on|off) ;; *) die "internet must be on/off";; esac
case "$GW_TOR" in on|off) ;; *) die "TOR must be on/off";; esac
case "$BACKBONE_PORT" in ''|*[!0-9]*) die "Invalid backbone port: $BACKBONE_PORT";; esac

ask_secret "Wallet password" WALLET_PW

SERVICE_NAME="paxwallet-gateway"
UNIT="/etc/systemd/system/${SERVICE_NAME}.service"
BIN_DST="${INSTALL_DIR}/paxwallet-${PAX_LANG}"
USER_HOME="/home/${SVC_USER}"
DATA_DIR="${USER_HOME}/.paxwallet"
CONFIG_FILE="${DATA_DIR}/annuncio_config.json"
ENV_FILE="${USER_HOME}/.paxwallet.env"
RNS_DIR="${USER_HOME}/.reticulum"
RNS_CFG="${RNS_DIR}/config"

echo
info "Language    : $PAX_LANG"
info "Arch        : $ARCH"
if [ "$DOWNLOAD_NEEDED" = "1" ]; then
  info "Binary      : (to download) https://github.com/${PAX_REPO}/releases/download/${PAX_RELEASE_TAG}/paxwallet-${PAX_LANG}"
else
  info "Binary      : $BIN_SRC"
fi
info "            -> $BIN_DST"
info "User        : $SVC_USER ($USER_HOME)"
info "Gateway     : $GW_NAME  internet=$GW_INET  tor=$GW_TOR"
info "Backbone    : 0.0.0.0:${BACKBONE_PORT} (BackboneInterface server)"
info "Unit        : $UNIT"
echo
read -r -p "Proceed with the installation? [Y/n]: " CONF || true
case "${CONF:-s}" in s|S|y|Y|"") ;; *) die "Cancelled.";; esac

# ---------- User ----------
if id "$SVC_USER" >/dev/null 2>&1; then
  ok "User '$SVC_USER' already exists."
else
  info "Creating system user '$SVC_USER'..."
  run_root useradd -r -m -d "$USER_HOME" -s /usr/sbin/nologin "$SVC_USER" \
    || run_root useradd -m -d "$USER_HOME" -s /usr/sbin/nologin "$SVC_USER"
  ok "User created."
fi
if id "$SVC_USER" >/dev/null 2>&1; then
  SVC_GROUP="$(id -gn "$SVC_USER")"
else
  SVC_GROUP="$SVC_USER"
fi

# ---------- Binary (download if needed, then install) ----------
if [ "$DOWNLOAD_NEEDED" = "1" ]; then
  URL="https://github.com/${PAX_REPO}/releases/download/${PAX_RELEASE_TAG}/paxwallet-${PAX_LANG}"
  if [ "$ARCH" = "arm64" ]; then
    die "No prebuilt arm64 binary in the release. Build on the server in a venv (python3 -m venv venv && source venv/bin/activate && ./build_wallet.sh), or use an x86_64 VPS."
  fi
  if [ "$DRY_RUN" = "1" ]; then
    info "[dry-run] would download: $URL"
  else
    info "Binary not found, downloading: $URL"
    DL_DIR="$(mktemp -d)"
    if command -v curl >/dev/null 2>&1; then
      curl -fL --retry 3 -o "$DL_DIR/paxwallet-${PAX_LANG}" "$URL" || die "Download failed: $URL"
    elif command -v wget >/dev/null 2>&1; then
      wget -O "$DL_DIR/paxwallet-${PAX_LANG}" "$URL" || die "Download failed: $URL"
    else
      die "curl or wget is required to download the binary."
    fi
    chmod +x "$DL_DIR/paxwallet-${PAX_LANG}"
    BIN_SRC="$DL_DIR/paxwallet-${PAX_LANG}"
    ok "Downloaded: $BIN_SRC"
  fi
fi

info "Installing binary into $INSTALL_DIR ..."
run_root install -Dm755 "$BIN_SRC" "$BIN_DST"
ok "Binary: $BIN_DST"

# ---------- Data dir + config ----------
info "Preparing data dir: $DATA_DIR"
run_root install -d -o "$SVC_USER" -g "$SVC_GROUP" -m 700 "$DATA_DIR"

if [ -e "$CONFIG_FILE" ]; then
  warn "Config already exists, NOT overwriting: $CONFIG_FILE"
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
    }
}
JSON
  run_root install -m 600 -o "$SVC_USER" -g "$SVC_GROUP" "$TMP_CFG" "$CONFIG_FILE"
  rm -f "$TMP_CFG"
  ok "Config created: $CONFIG_FILE"
fi

# ---------- Reticulum transport config (backbone server for remote clients) ----------
info "Configuring Reticulum backbone on 0.0.0.0:${BACKBONE_PORT} ($RNS_CFG)"
run_root install -d -o "$SVC_USER" -g "$SVC_GROUP" -m 700 "$RNS_DIR"
if [ -f "$RNS_CFG" ] && grep -q 'BackboneInterface' "$RNS_CFG"; then
  ok "BackboneInterface already configured, leaving it as-is."
else
  if [ -f "$RNS_CFG" ]; then
    run_root cp -a "$RNS_CFG" "${RNS_CFG}.bak" 2>/dev/null || true
    warn "Backed up existing Reticulum config to ${RNS_CFG}.bak"
  fi
  TMP_RNS="$(mktemp)"
  cat > "$TMP_RNS" <<RNS
[reticulum]
  enable_transport = Yes

[interfaces]
  [[VPS Backbone]]
    type = BackboneInterface
    interface_enabled = Yes
    listen_ip = 0.0.0.0
    port = ${BACKBONE_PORT}
RNS
  run_root install -m 644 -o "$SVC_USER" -g "$SVC_GROUP" "$TMP_RNS" "$RNS_CFG"
  rm -f "$TMP_RNS"
  ok "Reticulum config created with BackboneInterface on 0.0.0.0:${BACKBONE_PORT}"
fi

# ---------- Password (env file) ----------
info "Saving password to $ENV_FILE (mode 600) ..."
TMP_ENV="$(mktemp)"
( umask 077; printf 'PAX_WALLET_PASSWORD=%s\n' "$WALLET_PW" > "$TMP_ENV" )
run_root install -m 600 -o "$SVC_USER" -g "$SVC_GROUP" "$TMP_ENV" "$ENV_FILE"
rm -f "$TMP_ENV"
ok "Password saved (it will not be shown)."

# ---------- systemd unit ----------
info "Writing systemd unit: $UNIT"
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

# ---------- Enable and start ----------
info "systemctl daemon-reload + enable --now ..."
run_root systemctl daemon-reload
run_root systemctl enable "$SERVICE_NAME" >/dev/null 2>&1 || true
run_root systemctl restart "$SERVICE_NAME"

if [ "$DRY_RUN" != "1" ]; then
  sleep 2
  echo
  if run_root systemctl is-active --quiet "$SERVICE_NAME"; then
    ok "Service is ACTIVE."
  else
    warn "Service is NOT active: check the logs (below)."
  fi
fi

# ---------- Summary ----------
echo
echo "=================================================="
echo "${c_green}Installation complete.${c_nc}"
echo "=================================================="
SU="${SUDO:+$SUDO }"
cat <<EOF

  Status:   ${SU}systemctl status ${SERVICE_NAME}
  Logs:     ${SU}journalctl -u ${SERVICE_NAME} -f
  Restart:  ${SU}systemctl restart ${SERVICE_NAME}
  Stop:     ${SU}systemctl stop ${SERVICE_NAME}
  Uninstall:${SU}systemctl disable --now ${SERVICE_NAME}

  Data:     ${DATA_DIR}
  Config:   ${CONFIG_FILE}
  RNS cfg:  ${RNS_CFG}
  Password: ${ENV_FILE} (chmod 600)
  Binary:   ${BIN_DST}

  Backbone: listening on 0.0.0.0:${BACKBONE_PORT} (BackboneInterface server)

  IMPORTANT: open the backbone TCP port on the firewall, e.g.:
    ${SU}ufw allow ${BACKBONE_PORT}/tcp
    (or: ${SU}firewall-cmd --permanent --add-port=${BACKBONE_PORT}/tcp && ${SU}firewall-cmd --reload)

  To change name/internet/TOR: edit ${CONFIG_FILE} and restart the service.
  To change backbone port: edit ${RNS_CFG} and restart the service.
EOF
