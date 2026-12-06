[app]

title = PAX Wallet
package.name = paxwallet
package.domain = org.pax

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,json
source.exclude_exts = pyc,pyo,pyd,so,db,enc,sqlite
source.exclude_dirs = venv,android_build,.buildozer,.buildozer.root,app,build,dist,bin,__pycache__,node_modules,tests,tools,mingw64,WALLET2,.git,lib,doc,docs,target
# Core Rust (arm64) spedito come libreria nativa: core_wrapper la copia come wallet_core.so
android.add_libs_arm64_v8a = android_libs/arm64-v8a/libwallet_core.so
source.exclude_patterns = test_*.py,*.md,*.log

version = 1.2.0

requirements = python3,kivy,openssl,libbz2,cffi,cryptography,pynacl,pycryptodome,coincurve,ifaddr,xrpl-py,ECPy,Deprecated,wrapt,types-Deprecated,ecdsa,base58,mnemonic,bip32,requests,charset-normalizer,websockets,httpx,anyio,toml,colorama,typing-extensions,rns==1.6.2,pyserial,stellar-sdk==15.0.0,pydantic==2.12.3,pydantic-core,annotated-types,typing-inspection,xdrlib3,requests-sse,qrcode,pillow,pyzbar,bleak

android.api = 33
android.minapi = 24
android.ndk = 25c
android.ndk_path = /home/argo/.buildozer/android/platform/android-ndk-r25c
android.sdk_path = /home/argo/.buildozer/android/platform/android-sdk
android.sdk = 33
android.accept_sdk_license = True
android.archs = arm64-v8a

android.permissions = INTERNET,ACCESS_NETWORK_STATE,CAMERA,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,BLUETOOTH,BLUETOOTH_ADMIN,BLUETOOTH_SCAN,BLUETOOTH_CONNECT,ACCESS_FINE_LOCATION,CHANGE_WIFI_MULTICAST_STATE

android.entrypoint = org.kivy.android.PythonActivity

fullscreen = 0
# Artefatto di release: apk (piu' comodo da distribuire) invece di aab
android.release_artifact = apk
# Più orientamenti -> manifest "unspecified": l'app ruota con il device
orientation = portrait, landscape

[buildozer]
log_level = 2
warn_on_root = 1
