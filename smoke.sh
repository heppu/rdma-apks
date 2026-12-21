#!/bin/sh
# Exercise a clean install in an unprivileged workflow job.
set -eu
cp /feed/heppu-rdma-apks.rsa.pub /etc/apk/keys/
echo 'v3 /feed/alpine/v3.25' >> /etc/apk/repositories
apk add --no-cache mstflint perftest opensm
for cmd in mstflint mstmget_temp mstlink ib_write_bw opensm; do
  apk info -W "$(command -v "$cmd")"
done
mstflint -v
# perftest reports its version with exit code 1.
version=$(ib_write_bw -V 2>&1 || test "$?" = 1)
echo "$version" | grep '^Version: '
opensm --version
