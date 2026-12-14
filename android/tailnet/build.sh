#!/bin/zsh
set -eu
cd "${0:A:h}"
ndk="${ANDROID_NDK_HOME:-$ANDROID_HOME/ndk/27.0.12077973}"
export CC="$ndk/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android28-clang"
export GOOS=android GOARCH=arm64 CGO_ENABLED=1
out=../app/src/main/jniLibs/arm64-v8a
mkdir -p "$out"
go build -trimpath -buildmode=c-shared -tags=ts_omit_logtail -ldflags="-s -w -extldflags=-Wl,-z,max-page-size=16384" -o "$out/libmochinet.so" .
