#!/bin/bash
# Installa l'APK PAX Wallet su un dispositivo Android collegato via ADB.
# Uso: ./install_android.sh [release|debug]
set -e
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
cd "$(dirname "$0")"
MODE="${1:-release}"
PKG="org.pax.wallet"
if [[ "$MODE" == "debug" ]]; then APK="app/build/outputs/apk/debug/app-debug.apk"; else APK="dist/paxwallet-android-release.apk"; fi

echo -e "${BLUE}=== PAX Wallet - install Android ===${NC}"
if [[ ! -f "$APK" ]]; then
  echo -e "${RED}❌ APK non trovato: $APK${NC}"
  echo "   Esegui prima: ./build_android.sh $MODE"
  exit 1
fi
echo -e "${GREEN}APK: $APK${NC}"
sha256sum "$APK" || true

if ! command -v adb >/dev/null 2>&1; then echo -e "${RED}❌ adb non installato${NC}"; exit 1; fi
adb start-server >/dev/null 2>&1 || true
DEVICES="$(adb devices | awk 'NR>1 && $2=="device"{print $1}')"
UNAUTH="$(adb devices | awk 'NR>1 && $2=="unauthorized"{print $1}')"

if [[ -z "$DEVICES" ]]; then
  if [[ -n "$UNAUTH" ]]; then
    echo -e "${YELLOW}⚠️  Dispositivo rilevato ma NON autorizzato: accetta il popup 'Consentire il debug USB?' sul telefono.${NC}"
  else
    echo -e "${RED}❌ Nessun dispositivo ADB.${NC}"
    echo "   1) Cavo DATI + modalità USB 'Trasferimento file (MTP)'"
    echo "   2) Opzioni sviluppatore → Debug USB ON"
    echo "   3) Accetta il popup sul telefono (Consenti sempre)"
    echo "   4) adb kill-server && adb start-server && adb devices -l"
  fi
  exit 1
fi

echo -e "${GREEN}✅ Dispositivo: $DEVICES${NC}"
echo -e "${YELLOW}— Rimuovo eventuale installazione precedente ($PKG)…${NC}"
adb uninstall "$PKG" || true

echo -e "${BLUE}— Installo $APK${NC}"
if adb install -r "$APK"; then
  echo -e "${GREEN}✅ Installato.${NC}"
  adb shell pm list packages | grep "$PKG" || true
else
  echo -e "${RED}❌ Installazione fallita. Errori comuni:${NC}"
  echo "   INSTALL_FAILED_UPDATE_INCOMPATIBLE → firma diversa: disinstalla l'app e riprova"
  echo "   INSTALL_FAILED_USER_RESTRICTED → consenti origini sconosciute / impostazioni limitate"
  echo "   INSTALL_FAILED_VERIFICATION_FAILURE → Play Protect: Installa comunque"
  echo "   INSTALL_PARSE_FAILED_* → file corrotto (verifica SHA-256)"
  exit 1
fi
