#!/bin/bash
# Build one unsigned APK inside a disposable Alpine container.
set -euo pipefail

if [[ $# != 4 || ! $2 =~ ^[0-9]+(\.[0-9]+)+(-[0-9]+)?$ || ! $3 =~ ^[[:xdigit:]]{64}$ ]]; then
  echo "usage: $0 {mstflint|perftest|opensm} VERSION SHA256 OUTPUT_DIR" >&2
  exit 2
fi
name=$1
version=$2
sha256=$3
pkgver=${version//-/.}-r0
tag=$version
license=COPYING
flags=()
case $name in
  mstflint)
    repo=Mellanox/mstflint
    tag=v$version
    license=LICENSE
    description="Mellanox adapter firmware and diagnostics tools"
    depends="musl python3 libgcc libcrypto3 libexpat libstdc++ rdma-core-libs sqlite-libs xz-libs zlib"
    flags=(--enable-adb-generic-tools --enable-cables --enable-inband)
    ;;
  perftest)
    repo=linux-rdma/perftest
    description="RDMA bandwidth and latency benchmarks"
    depends="musl bash rdma-core-libs pciutils-libs"
    ;;
  opensm)
    repo=linux-rdma/opensm
    description="InfiniBand subnet manager"
    depends="musl rdma-core-libs"
    ;;
  *) echo "Unknown package: $name" >&2; exit 2 ;;
esac

mkdir -p "$4"
out=$(realpath "$4")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
apk add --no-cache curl tar su-exec build-base linux-headers autoconf automake libtool flex bison \
  pkgconf bsd-compat-headers expat-dev libnl3-dev openssl-dev pciutils-dev rdma-core-dev \
  sqlite-dev xz-dev zlib-dev python3

curl -fsSL --retry 3 "https://github.com/$repo/releases/download/$tag/$name-$version.tar.gz" -o source.tar.gz
echo "$sha256  source.tar.gz" | sha256sum -c -

# Give upstream tools access to their own scratch space and staging directory.
chmod 711 "$work"
mkdir src pkg home
chown nobody:nobody src pkg home
export HOME="$work/home"
as_builder() { su-exec nobody "$@"; }
as_builder tar -xzf source.tar.gz --strip-components=1 -C src
cd src

case $name in
  perftest)
    # musl lacks this sysconf key. Use perftest's existing sysfs fallback.
    as_builder sed -i '/size = sysconf(_SC_LEVEL1_DCACHE_LINESIZE);/d' src/perftest_parameters.c
    ;;
  opensm)
    # Replace glibc internals and handle musl's pointer-valued pthread_t.
    as_builder sed -i '/#include <bits\/wordsize.h>/d' include/complib/cl_debug_osd.h
    as_builder sed -i 's/__WORDSIZE/(__SIZEOF_LONG__ * 8)/g' include/complib/cl_types.h
    as_builder sed -i 's/pid = pthread_self();/pid = (pid_t)(uintptr_t)pthread_self();/' libopensm/osm_log.c
    as_builder sed -i 's/strtouq(/strtoull(/g' opensm/osm_db_files.c
    # OpenRC supervises OpenSM directly. Omit the upstream SysV startup script.
    as_builder sed -i '/^install-exec-hook:/,/^$/d' Makefile.am
    as_builder ./autogen.sh
    ;;
esac

export CFLAGS="-O2 -D_DEFAULT_SOURCE"
export CXXFLAGS="$CFLAGS"
as_builder ./configure --prefix=/usr --sysconfdir=/etc "${flags[@]}"
as_builder make -j8
as_builder make DESTDIR="$work/pkg" install-strip
as_builder install -Dm644 "$license" "$work/pkg/usr/share/licenses/$name/$license"
cd "$work"
chown -hR root:root pkg

apk mkpkg --files "$work/pkg" --output "$out/$name-$pkgver.apk" \
  --info "name:$name" --info "version:$pkgver" --info "arch:$(apk --print-arch)" \
  --info "description:$description" --info "url:https://github.com/$repo" \
  --info "license:GPL-2.0-only OR BSD-2-Clause" --info "depends:$depends"
