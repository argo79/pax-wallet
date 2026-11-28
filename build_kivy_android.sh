#!/usr/bin/env bash
# Build PAX Wallet (Kivy + Reticulum) per Android con buildozer.
#
# Codifica tutte le patch necessarie a python-for-android incontrate durante
# il porting (sono idempotenti: si possono rieseguire senza effetti collaterali).
#
# Uso:  ./build_kivy_android.sh            # debug
#       ./build_kivy_android.sh release    # release (non firmata)
set -euo pipefail
cd "$(dirname "$0")"

P4A=".buildozer/android/platform/python-for-android"
MODE="${1:-debug}"

# --- JDK 17 (Gradle 8.14 non gira su JDK 25: "class file major version 69") ---
if [ -z "${JAVA_HOME:-}" ]; then
  for p in /tmp/jdk17/jdk-17*/ /usr/lib/jvm/java-17-openjdk-amd64 /opt/jdk-17*/; do
    p="${p%/}"
    if [ -x "$p/bin/javac" ]; then export JAVA_HOME="$p"; break; fi
  done
fi
[ -n "${JAVA_HOME:-}" ] || { echo "ERRORE: serve un JDK 17 (JAVA_HOME)"; exit 1; }

# --- rustup (p4a compila cryptography/pydantic-core con Rust) ---
export PATH="$HOME/.cargo/bin:$PATH"
command -v rustup >/dev/null || { echo "ERRORE: rustup assente (curl https://sh.rustup.rs -sSf | sh)"; exit 1; }
rustup target list --installed | grep -q aarch64-linux-android || rustup target add aarch64-linux-android

# --- cmake: gli shim pip in ~/.local/bin possono essere rotti (libzbar usa cmake) ---
if [ -x /usr/bin/cmake ]; then
  mkdir -p /tmp/pax-bin
  ln -sf /usr/bin/cmake /tmp/pax-bin/cmake
  export PATH="/tmp/pax-bin:$PATH"
fi

# --- patch idempotenti a p4a ---
apply_p4a_patches() {
  [ -d "$P4A" ] || return 0

  ./venv/bin/python - "$P4A" <<'PY'
import sys
from pathlib import Path
p4a = Path(sys.argv[1])

# 1) get_recipe_env: l'hostpython 3.14 non deve caricare il pip dell'utente
#    (collisione ~/.local/lib/python3.14 -> ImportError: cannot import name 'cli')
r = p4a / "pythonforandroid/recipe.py"
s = r.read_text()
if "PYTHONNOUSERSITE" not in s:
    old = """        env = arch.get_env(with_flags_in_cc=with_flags_in_cc)

        for proxy_key in ['HTTP_PROXY', 'http_proxy', 'HTTPS_PROXY', 'https_proxy']:"""
    new = """        env = arch.get_env(with_flags_in_cc=with_flags_in_cc)

        # patch: evita il pip dell'utente per l'hostpython
        env['PYTHONNOUSERSITE'] = '1'
        env['PYTHONUSERBASE'] = '/tmp/nouser'

        for proxy_key in ['HTTP_PROXY', 'http_proxy', 'HTTPS_PROXY', 'https_proxy']:"""
    if s.count(old) == 1:
        s = s.replace(old, new, 1)
        r.write_text(s)

# 2) estensioni Rust: linkare libpython (altrimenti dlopen: PyExc_TypeError)
s = r.read_text()
if "-lpython{}" not in s:
    old = '''        env["RUSTFLAGS"] = "-Clink-args=-L{} -L{}".format(
            self.ctx.get_libs_dir(arch.arch), join(realpython_dir, "android-build")
        )'''
    new = '''        env["RUSTFLAGS"] = "-Clink-args=-L{} -L{} -lpython{}".format(
            self.ctx.get_libs_dir(arch.arch), join(realpython_dir, "android-build"),
            self.python_major_minor_version,
        )'''
    if s.count(old) == 1:
        r.write_text(s.replace(old, new, 1))

# 3) recipe kivy: pkg-config host inietta -I/usr/include/... -> clash con NDK
k = p4a / "pythonforandroid/recipes/kivy/__init__.py"
if k.exists():
    s = k.read_text()
    if "PKG_CONFIG_LIBDIR" not in s:
        old = """    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)

        # Taken from CythonRecipe"""
        new = """    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)

        # patch: nessun pkg-config host (evita -I/usr/include/x86_64-linux-gnu)
        env['PKG_CONFIG_LIBDIR'] = '/nonexistent'
        env['PKG_CONFIG_PATH'] = ''
        env['PKG_CONFIG_SYSROOT_DIR'] = ''

        # Taken from CythonRecipe"""
        if s.count(old) == 1:
            k.write_text(s.replace(old, new, 1))

# 4) niente "pip install -U pip" nel venv di build (mixa versioni di pip)
b = p4a / "pythonforandroid/build.py"
if b.exists():
    s = b.read_text()
    old = '"source venv/bin/activate && pip install -U pip"'
    if old in s:
        b.write_text(s.replace(old, '"source venv/bin/activate && pip --version"', 1))
print("[patch] p4a aggiornato")
PY
}
apply_p4a_patches

# --- Gradle: il settings.gradle del progetto Kotlin confonde il build p4a ---
GRADLE_BAK="settings.gradle.paxkotlin"
restore_gradle() {
  if [ -f "$GRADLE_BAK" ] && [ ! -f settings.gradle ]; then
    mv "$GRADLE_BAK" settings.gradle
  fi
}
trap restore_gradle EXIT
if [ -f settings.gradle ]; then mv settings.gradle "$GRADLE_BAK"; fi

# --- build ---
if [ "$MODE" = "release" ]; then
  ./venv/bin/buildozer android release
else
  ./venv/bin/buildozer android debug
fi
