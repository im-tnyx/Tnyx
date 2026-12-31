#!/usr/bin/env bash
set -euo pipefail
umask 077
mkdir -p /tmp/home
export HOME=/tmp/home
apksigner sign --ks /keys/test.jks --ks-key-alias "$ANDROID_KEY_ALIAS" \
  --ks-pass env:ANDROID_KEYSTORE_PASSWORD --key-pass env:ANDROID_KEY_PASSWORD \
  --v1-signing-enabled false --v2-signing-enabled true --v3-signing-enabled true \
  --v4-signing-enabled false --out /signed/TNYX-debug.apk /input/TNYX-debug.apk
