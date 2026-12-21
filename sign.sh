#!/bin/sh
# Runs offline. Only the public feed directory is persisted.
set -eu
umask 077
cat > /run/apk.rsa
mkdir /run/keys
cp /feed/heppu-rdma-apks.rsa.pub /run/keys/
cd /feed/alpine/v3.25/x86_64
umask 022
# Only the three previously inspected, unsigned local inputs reach adbsign.
apk adbsign --allow-untrusted --reset-signatures --sign-key /run/apk.rsa ./*.apk
apk verify --keys-dir /run/keys ./*.apk
apk mkndx --keys-dir /run/keys --sign-key /run/apk.rsa -o Packages.adb ./*.apk
apk verify --keys-dir /run/keys Packages.adb
chmod 644 ./*.apk Packages.adb
