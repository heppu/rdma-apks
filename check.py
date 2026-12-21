"""Check the exact installation manifest before a package can be signed."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from sources import PROJECTS


def inventory(package):
    if set(package) != {"info", "paths"}:
        raise ValueError("Unexpected APK sections (scripts or triggers)")
    info = package["info"]
    if set(info) != {"name", "version", "hashes", "arch", "url", "license", "description",
                     "installed-size", "depends"}:
        raise ValueError("Unexpected package metadata")
    if info["arch"] != "x86_64" or not 0 < info["installed-size"] < 300_000_000:
        raise ValueError("Unexpected architecture or size")
    entries = ["depends " + " ".join(sorted(info["depends"]))]
    for directory in package["paths"]:
        if directory["acl"] != {"user": "root", "group": "root", "mode": 0o755}:
            raise ValueError("Unsafe directory permissions")
        parent = directory.get("name", "")
        if parent and (not re.fullmatch(r"usr(?:/[-a-zA-Z0-9_+.]+)*", parent)
                       or ".." in parent.split("/")):
            raise ValueError("Unexpected directory")
        entries.append(f"dir /{parent}")
        for f in directory.get("files", []):
            if "/" in f["name"] or f["name"] in ("", ".", ".."):
                raise ValueError("Invalid basename")
            path = f"{parent}/{f['name']}"
            if not re.fullmatch(r"usr/[-a-zA-Z0-9_+./]+", path) or ".." in path.split("/"):
                raise ValueError("Unexpected file path")
            mode = f["acl"]["mode"]
            if f["acl"] != {"user": "root", "group": "root", "mode": mode}:
                raise ValueError("Unexpected file ownership or attributes")
            if "target" in f:
                target = bytes.fromhex(f["target"])
                if mode != 0o777 or not re.fullmatch(rb"\x00\xa0[-a-zA-Z0-9_+./]+", target):
                    raise ValueError("Unexpected link or device")
                dest = target[2:].decode()
                if dest.startswith("/") or ".." in dest.split("/"):
                    raise ValueError("Unsafe link target")
                entries.append(f"link /{path} -> {dest}")
            elif mode in (0o644, 0o755) and "hash" in f:
                entries.append(f"{mode:o} /{path}")
            else:
                raise ValueError("Unsafe file mode or type")
    return "\n".join(sorted(entries)) + "\n"


def main():
    name, version, directory = sys.argv[1:]
    pkgver = version.replace("-", ".") + "-r0"
    path = Path(directory).resolve()
    apk, = path.iterdir()
    if (apk.is_symlink() or not apk.is_file() or apk.name != f"{name}-{pkgver}.apk"
            or apk.stat().st_size > 100_000_000):
        raise ValueError("Unexpected build output")
    data = subprocess.check_output([
        "docker", "run", "--rm", "--network=none", "--read-only", "--cap-drop=ALL",
        "--user=65534:65534", "--memory=512m", "-v", f"{path}:/in:ro", os.environ["ALPINE"],
        "apk", "adbdump", "--format", "json", "/in/" + apk.name,
    ])
    package = json.loads(data)
    info = package["info"]
    if (info["name"], info["version"], info["url"]) != (name, pkgver, "https://github.com/" + PROJECTS[name][0]):
        raise ValueError("Wrong APK identity")
    manifest = inventory(package)
    if manifest != Path("manifests", name).read_text():
        raise ValueError(f"{name}: installation manifest changed, review before signing")


if __name__ == "__main__":
    main()
