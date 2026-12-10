#!/usr/bin/env python3
"""List Qubes R4.3 dom0 kernel packages in each yum repository.

Reads repodata/repomd.xml and the primary metadata of
https://yum.qubes-os.org/r4.3/<repo>/<sub>/ for repo in current,
current-testing and security-testing, and prints every kernel* package with
its version, location, size and the sha256 recorded in the metadata.

Usage: query-repo-kernels.py [--json OUT.json] [--base URL] [--sub dom0/fc41]
       query-repo-kernels.py --newest [--json OUT.json]
           prints "<flavor> <version-release>" for the newest kernel and
           kernel-latest in current and current-testing
Needs only python3, curl and (if the metadata is zstd-compressed) zstd.
"""
import argparse
import gzip
import json
import lzma
import subprocess
import sys
import xml.etree.ElementTree as ET

REPOS = ("current", "current-testing", "security-testing")
NAMES = (
    "kernel",
    "kernel-devel",
    "kernel-modules",
    "kernel-latest",
    "kernel-latest-devel",
    "kernel-latest-modules",
    "kernel-qubes-vm",
    "kernel-latest-qubes-vm",
)
NS = {
    "repo": "http://linux.duke.edu/metadata/repo",
    "c": "http://linux.duke.edu/metadata/common",
    "rpm": "http://linux.duke.edu/metadata/rpm",
}


def fetch(url):
    out = subprocess.run(
        ["curl", "-fsSL", "--max-time", "300", "--retry", "3", url],
        check=True,
        capture_output=True,
    )
    return out.stdout


def decompress(name, data):
    if name.endswith(".gz"):
        return gzip.decompress(data)
    if name.endswith(".xz"):
        return lzma.decompress(data)
    if name.endswith(".zst"):
        return subprocess.run(
            ["zstd", "-dc"], input=data, check=True, capture_output=True
        ).stdout
    return data


def version_sort_key(vr):
    parts = []
    for chunk in vr.replace("-", ".").split("."):
        parts.append((0, int(chunk), "") if chunk.isdigit() else (1, 0, chunk))
    return parts


def query(base, sub, repo):
    url = f"{base}/{repo}/{sub}"
    repomd = ET.fromstring(fetch(f"{url}/repodata/repomd.xml"))
    primary = None
    for data in repomd.findall("repo:data", NS):
        if data.get("type") == "primary":
            primary = data.find("repo:location", NS).get("href")
            revision = repomd.findtext("repo:revision", default="", namespaces=NS)
    if primary is None:
        raise SystemExit(f"no primary metadata in {url}")
    root = ET.fromstring(decompress(primary, fetch(f"{url}/{primary}")))
    pkgs = []
    for pkg in root.findall("c:package", NS):
        name = pkg.findtext("c:name", namespaces=NS)
        if name not in NAMES:
            continue
        ver = pkg.find("c:version", NS)
        csum = pkg.find("c:checksum", NS)
        pkgs.append(
            {
                "repo": repo,
                "name": name,
                "arch": pkg.findtext("c:arch", namespaces=NS),
                "version": ver.get("ver"),
                "release": ver.get("rel"),
                "vr": f"{ver.get('ver')}-{ver.get('rel')}",
                "location": f"{url}/{pkg.find('c:location', NS).get('href')}",
                "size": int(pkg.find("c:size", NS).get("package")),
                "checksum_type": csum.get("type"),
                "checksum": csum.text,
            }
        )
    return revision, primary, pkgs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://yum.qubes-os.org/r4.3")
    ap.add_argument("--sub", default="dom0/fc41")
    ap.add_argument("--json")
    ap.add_argument("--newest", action="store_true")
    args = ap.parse_args()

    result = {"base": args.base, "sub": args.sub, "repos": {}}
    newest = []
    for repo in REPOS:
        revision, primary, pkgs = query(args.base, args.sub, repo)
        result["repos"][repo] = {"revision": revision, "primary": primary, "packages": pkgs}
        if not args.newest:
            print(f"== {repo} ({args.sub}, repomd revision {revision})")
        for name in NAMES:
            vrs = sorted({p["vr"] for p in pkgs if p["name"] == name}, key=version_sort_key)
            latest = vrs[-1] if vrs else "-"
            if args.newest:
                if name in ("kernel", "kernel-latest") and vrs and repo != "security-testing":
                    if (name, latest) not in newest:
                        newest.append((name, latest))
            else:
                print(f"  {name:24s} newest {latest:28s} all: {' '.join(vrs) or '-'}")
    for name, vr in newest:
        print(name, vr)
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(result, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
