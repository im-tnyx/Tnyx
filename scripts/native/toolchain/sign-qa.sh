#!/usr/bin/env bash
set -euo pipefail
umask 077
export HOME=/tmp/home
mkdir -p "$HOME"
export QA_KEY_PASSWORD
QA_KEY_PASSWORD=$(openssl rand -hex 32)
keytool -genkeypair -keystore /tmp/ephemeral.jks -storetype JKS \
  -alias qa -storepass:env QA_KEY_PASSWORD -keypass:env QA_KEY_PASSWORD \
  -keyalg RSA -keysize 3072 -validity 2 -dname 'CN=TNYX Local QA' >/dev/null 2>&1
zipalign -P 16 -f 4 /input/TNYX-unsigned.apk /tmp/aligned.apk
apksigner sign --ks /tmp/ephemeral.jks --ks-key-alias qa \
  --ks-pass env:QA_KEY_PASSWORD --key-pass env:QA_KEY_PASSWORD \
  --v1-signing-enabled false --v2-signing-enabled true --v3-signing-enabled true \
  --v4-signing-enabled false --out /signed/TNYX-debug.apk /tmp/aligned.apk
keytool -exportcert -keystore /tmp/ephemeral.jks -alias qa \
  -storepass:env QA_KEY_PASSWORD 2>/dev/null | sha256sum | cut -d' ' -f1
