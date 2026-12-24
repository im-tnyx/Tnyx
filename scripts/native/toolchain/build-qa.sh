#!/usr/bin/env bash
set -euo pipefail
umask 022
mkdir -p /work/source /work/home /work/tmp
export HOME=/work/home TMPDIR=/work/tmp
export JAVA_TOOL_OPTIONS='-Duser.home=/work/home -Djava.io.tmpdir=/work/tmp'
export GRADLE_USER_HOME=/work/gradle
export CMAKE_BUILD_PARALLEL_LEVEL=1
export TNYX_APP_VARIANT=qa EXPO_NO_DOTENV=1 EXPO_NO_TELEMETRY=1 CI=true
export HTTPS_PROXY="http://${DEPENDENCY_PROXY_IP}:8080"
export HTTP_PROXY="$HTTPS_PROXY"
export NODE_USE_ENV_PROXY=1
tar -xf /input/source.tar -C /work/source
cd /work/source
test "$(sha256sum pnpm-lock.yaml | cut -d' ' -f1)" = "$SOURCE_LOCK_SHA256"
printf 'QA_STEP=install\n'
pnpm install --frozen-lockfile --ignore-scripts --store-dir /work/pnpm-store
printf 'QA_STEP=prepare\n'
node --input-type=module -e '
import { prepare } from "/opt/tnyx/scripts/native/prepare-android.mjs";
await prepare("/work/source", { wrapperJarPath: "/opt/tnyx/gradle-wrapper.jar" });
'
printf 'QA_STEP=disable-build-signing\n'
python3 -I -B - <<'PY'
from pathlib import Path
gradle = Path('/work/source/apps/mobile/android/app/build.gradle')
text = gradle.read_text()
anchor = 'signingConfig signingConfigs.debug'
if text.count(anchor) not in (1, 2):
    raise ValueError('Unrecognized generated debug signing configuration')
gradle.write_text(text.replace(anchor, 'signingConfig null'))
key = gradle.parent / 'debug.keystore'
key.unlink(missing_ok=True)
PY
printf 'QA_STEP=native-compile\n'
cd apps/mobile/android
gradle :app:assembleDebug --no-daemon --max-workers=1 --console=plain \
  -Dorg.gradle.jvmargs=-Xmx2048m \
  -Pkotlin.compiler.execution.strategy=in-process \
  -Pkotlin.daemon.jvmargs=-Xmx512m \
  -Dhttps.proxyHost="$DEPENDENCY_PROXY_IP" -Dhttps.proxyPort=8080 \
  -Dhttp.proxyHost="$DEPENDENCY_PROXY_IP" -Dhttp.proxyPort=8080 \
  -PreactNativeArchitectures=arm64-v8a,x86_64 -Pandroid.ndkVersion=27.1.12297006
test -f app/build/outputs/apk/debug/app-debug-unsigned.apk
cp app/build/outputs/apk/debug/app-debug-unsigned.apk /output/TNYX-unsigned.apk
printf 'QA_STEP=complete\n'
