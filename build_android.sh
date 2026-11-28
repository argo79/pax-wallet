#!/bin/bash
# ============================================================
# SCRIPT DI COMPILAZIONE ANDROID (APK) - PAX Wallet
# Uso: ./build_android.sh [debug|release]
# ============================================================
set -e

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'

MODE="${1:-debug}"
case "$MODE" in
  debug|release) ;;
  *) echo -e "${RED}❌ Uso: $0 [debug|release]${NC}"; exit 1 ;;
 esac
TASK="assemble$(echo "${MODE:0:1}" | tr '[:lower:]' '[:upper:]')${MODE:1}"

cd "$(dirname "$0")"

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}    PAX WALLET - ANDROID BUILDER${NC}"
echo -e "${BLUE}========================================${NC}"

# --- Android SDK ---
if [[ -z "$ANDROID_HOME" && -z "$ANDROID_SDK_ROOT" ]]; then
  for p in "$HOME/.buildozer/android/platform/android-sdk" "$HOME/Android/Sdk" "/usr/lib/android-sdk"; do
    [[ -d "$p" ]] && export ANDROID_HOME="$p" && break
  done
fi
export ANDROID_SDK_ROOT="${ANDROID_HOME:-$ANDROID_SDK_ROOT}"
if [[ -z "$ANDROID_HOME" || ! -d "$ANDROID_HOME" ]]; then
  echo -e "${RED}❌ Android SDK non trovato. Imposta ANDROID_HOME.${NC}"; exit 1
fi
echo -e "${GREEN}✅ Android SDK: $ANDROID_HOME${NC}"

# --- Java (preferisci 17/21 con javac, altrimenti quello corrente) ---
if [[ -z "$JAVA_HOME" ]]; then
  for p in /usr/lib/jvm/java-17-openjdk-amd64 /usr/lib/jvm/java-21-openjdk-amd64 /tmp/jdk17/jdk-17*/ /opt/jdk-17*/; do
    p="${p%/}"
    [[ -x "$p/bin/javac" ]] && export JAVA_HOME="$p" && break
  done
fi
[[ -n "$JAVA_HOME" ]] && echo -e "${GREEN}✅ JAVA_HOME: $JAVA_HOME${NC}"

# --- Gradle (wrapper preferito) ---
if [[ -x "./gradlew" ]]; then GRADLE_CMD="./gradlew"
elif command -v gradle >/dev/null 2>&1; then GRADLE_CMD="gradle"
elif [[ -x "/opt/gradle/gradle-8.13/bin/gradle" ]]; then GRADLE_CMD="/opt/gradle/gradle-8.13/bin/gradle"
else echo -e "${RED}❌ Gradle non trovato (./gradlew o gradle).${NC}"; exit 1; fi
echo -e "${GREEN}✅ Gradle: $GRADLE_CMD ($($GRADLE_CMD --version 2>/dev/null | grep '^Gradle' | head -1))${NC}"

# --- Avviso firma release ---
if [[ "$MODE" == "release" && ! -f keystore.properties ]]; then
  echo -e "${YELLOW}⚠️  keystore.properties assente: APK release NON firmato.${NC}"
  echo -e "${YELLOW}   Per firmare: vedi SIGNING.md (richiede JDK 17/21).${NC}"
fi

echo -e "${BLUE}🔨 Build: :app:${TASK}${NC}"
$GRADLE_CMD ":app:${TASK}" --no-daemon --console=plain

echo ""
echo -e "${GREEN}✅ Build completata.${NC}"
ls -la "app/build/outputs/apk/${MODE}" 2>/dev/null || true
