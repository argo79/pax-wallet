# Firma della release Android (opzionale)

La build **debug** non richiede firma. Per una **release firmata**, segui questi passi
in un ambiente con **JDK 17/21** (AGP 8.5.2 non supporta JDK 25).

## 1) Crea il keystore

```bash
keytool -genkeypair -v \
  -keystore pax-wallet-release.jks \
  -alias paxwallet \
  -keyalg RSA -keysize 2048 -validity 10000
```

## 2) Crea `keystore.properties` nella root (NON committarlo, è in .gitignore)

```properties
storeFile=pax-wallet-release.jks
storePassword=LA_TUA_PASSWORD
keyAlias=paxwallet
keyPassword=LA_TUA_KEY_PASSWORD
```

## 3) Aggiungi il signing a `app/build.gradle`

All'inizio del file (dopo `plugins { ... }`):

```groovy
def keystoreFile = rootProject.file('keystore.properties')
def keystoreProps = new Properties()
if (keystoreFile.exists()) {
    keystoreFile.withInputStream { keystoreProps.load(it) }
}
```

Dentro `android { }`, prima di `buildTypes { }`:

```groovy
    signingConfigs {
        if (keystoreFile.exists()) {
            release {
                storeFile rootProject.file(keystoreProps['storeFile'])
                storePassword keystoreProps['storePassword']
                keyAlias keystoreProps['keyAlias']
                keyPassword keystoreProps['keyPassword']
            }
        }
    }
```

Nel blocco `buildTypes { release { ... } }` aggiungi:

```groovy
            if (keystoreFile.exists()) {
                signingConfig signingConfigs.release
            }
```

## 4) Compila

```bash
./build_android.sh release
```

L'APK firmato sarà in `app/build/outputs/apk/release/`.
