FROM eclipse-temurin:17.0.18_8-jdk-jammy@sha256:e3974f13922cd530c157e71702a2ceb7bb2c77fde9bd7f75122a96740e001282 AS jdk
FROM node:24.22.3-bookworm@sha256:2f6533894e81c654764273b03a065aa3265fa50db292ba8348b6c4bb77233e98
COPY --from=jdk /opt/java/openjdk /opt/java/openjdk
COPY scripts/native/toolchain/archives.json scripts/native/toolchain/install.py /opt/tnyx/scripts/native/toolchain/
ARG ACCEPT_ANDROID_SDK_LICENSE
RUN --mount=type=bind,source=archives,target=/archives,readonly python3 -I -B /opt/tnyx/scripts/native/toolchain/install.py
COPY scripts /opt/tnyx/scripts
ENV JAVA_HOME=/opt/java/openjdk ANDROID_HOME=/opt/android ANDROID_SDK_ROOT=/opt/android
ENV PATH="/opt/java/openjdk/bin:/opt/gradle/bin:/opt/android/build-tools/37.0.0:/opt/android/cmdline-tools/latest/bin:${PATH}"
RUN node --version && pnpm --version && java -version && gradle --version && python3 --version \
    && test -s /opt/android/platforms/android-37.0/android.jar \
    && test -x /opt/android/ndk/27.1.12297006/toolchains/llvm/prebuilt/linux-x86_64/bin/clang
USER 1000:1000
RUN test -r /opt/android/cmake/3.22.1/source.properties \
    && /opt/android/cmake/3.22.1/bin/cmake --version \
    && test -r /opt/android/ndk/27.1.12297006/source.properties \
    && test -x /opt/android/cmdline-tools/latest/bin/apkanalyzer
RUN JAVA_TOOL_OPTIONS=-Duser.home=/tmp sdkmanager --sdk_root=/opt/android --list_installed
WORKDIR /work
