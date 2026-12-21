#!/usr/bin/env python3
"""Resolve stable releases of the three allowed GitHub projects."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.request import urlopen

# repo, repo id, owner id, initial version and verified source archive digest.
PROJECTS = {
    "mstflint": ("Mellanox/mstflint", 73171042, 5813145, "4.38.1-1",
                 "5496ece0147f10aac30a01de3c4f11bd246bc75d2fefa0b96ab8194c2cd2f0a0"),
    "perftest": ("linux-rdma/perftest", 70806664, 22179970, "26.10.10",
                 "4eca6d3e12f7d96ab0887e7a45042dd2a2e97bb134e80d52bf98c69146e6fa9c"),
    "opensm": ("linux-rdma/opensm", 136346290, 22179970, "3.3.24",
               "a3335e371a4b044427574dff9d324c6c334e502e8facdf58bc070ee151d7e460"),
}


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{path}"]))


def number(version):
    return tuple(map(int, re.split("[.-]", version)))


def resolve(name, previous):
    repo, repo_id, owner_id, initial, pinned = PROJECTS[name]
    project = api(repo)
    if (project["full_name"], project["id"], project["owner"]["id"]) != (repo, repo_id, owner_id):
        raise ValueError(f"{repo}: upstream identity changed")
    release = api(f"{repo}/releases/latest")
    tag = release["tag_name"]
    pattern = r"v(\d+\.\d+\.\d+-\d+)" if name == "mstflint" else r"(\d+\.\d+\.\d+)"
    match = re.fullmatch(pattern, tag, re.ASCII)
    if not match or release["draft"] or release["prerelease"]:
        raise ValueError(f"{repo}: unexpected release")
    version = match[1]
    filename = f"{name}-{version}.tar.gz"
    asset, = [a for a in release["assets"] if a["name"] == filename and a["state"] == "uploaded"]
    url = f"https://github.com/{repo}/releases/download/{tag}/{filename}"
    if asset["browser_download_url"] != url:
        raise ValueError(f"{repo}: unexpected asset URL")
    digest = asset.get("digest")
    # OpenSM 3.3.24 predates asset digests on GitHub.
    if not digest and name == "opensm" and version == initial:
        digest = "sha256:" + pinned
    if not digest or not re.fullmatch("sha256:[0-9a-f]{64}", digest):
        raise ValueError(f"{repo}: missing SHA256")
    sha = digest[7:]
    for old, checksum in [(initial, pinned), (previous["version"], previous["sha256"])]:
        if number(version) < number(old) or (number(version) == number(old) and
                                              (version != old or sha != checksum)):
            raise ValueError(f"{repo}: release rollback or changed archive")
    return {"version": version, "sha256": sha, "url": url}


def alpine_image():
    base = Path("Dockerfile").read_text().splitlines()[0]
    if not re.fullmatch(r"FROM alpine:3\.25@sha256:[0-9a-f]{64}", base):
        raise ValueError("Expected a digest-pinned Alpine 3.25 base")
    return base.removeprefix("FROM ")


def main():
    alpine = alpine_image()
    releases = api("heppu/rdma-apks/releases?per_page=100")
    previous = {}
    for release in releases:
        if not release["draft"]:
            if not release["immutable"] or not re.fullmatch(r"alpine-3\.25-\d+-\d+", release["tag_name"]):
                raise ValueError("Unexpected previous release")
            url = f"https://github.com/heppu/rdma-apks/releases/download/{release['tag_name']}/sources.json"
            with urlopen(url, timeout=30) as response:
                raw = response.read()
            asset, = [a for a in release["assets"] if a["name"] == "sources.json"]
            if asset["digest"] != "sha256:" + hashlib.sha256(raw).hexdigest():
                raise ValueError("Invalid source manifest digest")
            previous = json.loads(raw)
            if set(previous) != set(PROJECTS):
                raise ValueError("Incomplete previous release")
            break
    if not previous and len(releases) == 100:
        raise ValueError("Too many drafts to determine previous release")
    sources = {n: resolve(n, previous[n] if previous else {"version": p[3], "sha256": p[4]})
               for n, p in PROJECTS.items()}
    text = json.dumps(sources, sort_keys=True, indent=2)
    print(text)
    Path("sources.json").write_text(text + "\n")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("alpine=" + alpine, file=out)
            print("changed=" + str(previous != sources).lower(), file=out)
            print("sources=" + json.dumps(sources), file=out)


if __name__ == "__main__":
    main()
