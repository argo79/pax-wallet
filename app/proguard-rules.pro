# PAX Wallet - regole R8 (la release ha minifyEnabled false, qui per completezza)
-keep class org.xrpl.** { *; }
-keep class org.bouncycastle.** { *; }
-dontwarn org.xrpl.**
-dontwarn org.bouncycastle.**
