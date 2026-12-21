# RDMA APKs for Alpine Linux

Signed x86_64 packages for Alpine 3.25. The feed contains [mstflint](https://github.com/Mellanox/mstflint), [perftest](https://github.com/linux-rdma/perftest) and [OpenSM](https://github.com/linux-rdma/opensm). Each [release](https://github.com/heppu/rdma-apks/releases) includes the packages, signed APK v3 index, public key and source URLs with SHA256 digests.

## Install

Use apk-tools 3. Verify the public key fingerprint against a trusted copy before installing. The example uses a temporary key directory so that the package key is trusted only for this invocation. Run as root.

```sh
set -eu
keys=$(mktemp -d)
cp /etc/apk/keys/*.pub "$keys/"
key="$keys/heppu-rdma-apks.rsa.pub"
wget -qO "$key" https://heppu.github.io/rdma-apks/heppu-rdma-apks.rsa.pub
echo "4338093a0debab7076c718f3c90a64e793fac5882c452290b25303a75ff9fc6b  $key" | sha256sum -c -
apk add --keys-dir "$keys" --repository-config 'v3 https://heppu.github.io/rdma-apks/alpine/v3.25' mstflint perftest
```

Add `opensm` on the host that runs the subnet manager. Repeat the command with `--upgrade` to update. Packages include upstream license notices in `/usr/share/licenses`.

## Release process

At 03:17 UTC daily, GitHub Actions checks the latest stable releases against the last published source manifest. A new upstream release triggers a full rebuild. A manual run on main also rebuilds unchanged sources. The build jobs have no signing credentials. They check source digests and run upstream builds as an unprivileged user in disposable Alpine containers.

The signing job checks each APK against the reviewed package identity, file list, modes, symlinks and dependencies. A separate offline container signs the APKs and index using a dedicated key from the main-only `apk-signing` environment. A clean Alpine installation and smoke tests must pass before publication. Releases are immutable. GitHub Pages serves the current index and packages.

Verify a downloaded package's GitHub build provenance with `gh attestation verify FILE.apk --repo heppu/rdma-apks`. The package key verifies distribution integrity. Automated upgrades still trust upstream maintainers and their release assets. Review unexpected changes to tags, checksums, paths or dependencies before updating the recipes and manifests. GitHub may disable scheduled workflows on inactive public repositories after 60 days.

## Local build

Run `python3 sources.py` with an authenticated GitHub CLI to resolve source versions and checksums. Then build each package with `./build.sh NAME VERSION SHA256 OUTPUT_DIR` inside a disposable Alpine 3.25 container with Bash installed. Use a separate output directory per package. The resulting packages are unsigned. The workflow shows the full validation and signing sequence.

## Contributing

Open a pull request against `main`. CI builds all three unsigned packages
and validates their manifests without access to the signing key. CodeQL
checks Python and GitHub Actions. Dependabot checks pinned actions and
the Alpine container weekly. Review changes to the Dockerfile carefully,
since its first line also pins the base for signing and smoke tests.

See the [security policy](SECURITY.md) to report a vulnerability privately.
