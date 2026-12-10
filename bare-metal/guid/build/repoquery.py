#!/usr/bin/python3
"""Find and fetch packages in the Qubes R4.3 dom0/fc41 repositories.

  repoquery.py list NAME...             every VERSION-RELEASE.ARCH of each NAME, per repository
  repoquery.py fetch DEST NAME VER-REL ARCH[,ARCH...]
                                        download NAME-VER-REL.ARCH.rpm into DEST, check its sha256
                                        against the repository metadata, print one provenance line
                                        per file (sha256, file, repository URL, other repositories
                                        listing the same file, build time)

The metadata comes over HTTPS from yum.qubes-os.org; repomd.xml.asc is not checked here.
in-container.sh checks every RPM signature with the pinned Qubes release 4.3 key.
Needs python3 and the zstd binary.
"""
import collections
import hashlib
import os
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET

BASE = 'https://yum.qubes-os.org/r4.3/%s/dom0/fc41/'
REPOS = ('current', 'current-testing', 'security-testing')
NS = {'r': 'http://linux.duke.edu/metadata/repo', 'c': 'http://linux.duke.edu/metadata/common'}
Pkg = collections.namedtuple('Pkg', 'repo url name ver arch loc sha btime')
_cache = {}


def primary(repo):
    if repo not in _cache:
        url = BASE % repo
        root = ET.fromstring(urllib.request.urlopen(url + 'repodata/repomd.xml', timeout=60).read())
        loc = [d.find('r:location', NS).get('href') for d in root.findall('r:data', NS)
               if d.get('type') == 'primary'][0]
        raw = urllib.request.urlopen(url + loc, timeout=300).read()
        if loc.endswith('.zst'):
            raw = subprocess.run(['zstd', '-dc'], input=raw, capture_output=True, check=True).stdout
        elif loc.endswith('.gz'):
            import gzip
            raw = gzip.decompress(raw)
        _cache[repo] = (url, ET.fromstring(raw))
    return _cache[repo]


def vkey(v):
    return tuple((0, int(x), '') if x.isdigit() else (1, 0, x) for x in v.replace('-', '.').split('.'))


def packages(names):
    for repo in REPOS:
        url, pr = primary(repo)
        for p in pr.findall('c:package', NS):
            name = p.find('c:name', NS).text
            if name not in names:
                continue
            v = p.find('c:version', NS)
            ck = p.find('c:checksum', NS)
            if ck.get('type') != 'sha256':
                continue
            yield Pkg(repo, url, name, v.get('ver') + '-' + v.get('rel'), p.find('c:arch', NS).text,
                      p.find('c:location', NS).get('href'), ck.text, p.find('c:time', NS).get('build'))


def cmd_list(names):
    per = {}
    for p in packages(set(names)):
        per.setdefault((p.name, p.repo), set()).add('%s.%s' % (p.ver, p.arch))
    for name in names:
        for repo in REPOS:
            vers = sorted(per.get((name, repo), ()), key=vkey)
            print('%-28s %-17s %s' % (name, repo, ' '.join(vers) or '-'))


def cmd_fetch(dest, name, ver, arches):
    os.makedirs(dest, exist_ok=True)
    found = {}
    seen_in = {}
    for p in packages({name}):
        if p.ver == ver and p.arch in arches:
            seen_in.setdefault(p.arch, []).append(p.repo)
            found.setdefault(p.arch, p)
    missing = [a for a in arches if a not in found]
    if missing:
        sys.exit('%s-%s: no %s package in %s' % (name, ver, '/'.join(missing), ', '.join(REPOS)))
    for arch in arches:
        p = found[arch]
        path = os.path.join(dest, os.path.basename(p.loc))
        if not (os.path.exists(path) and hashlib.sha256(open(path, 'rb').read()).hexdigest() == p.sha):
            data = urllib.request.urlopen(p.url + p.loc, timeout=300).read()
            got = hashlib.sha256(data).hexdigest()
            if got != p.sha:
                sys.exit('%s: sha256 %s does not match the repository metadata %s' % (p.loc, got, p.sha))
            with open(path + '.part', 'wb') as f:
                f.write(data)
            os.rename(path + '.part', path)
        print('%s  %s  (from %s%s, listed in: %s; build time %s; sha256 matches repo metadata)'
              % (p.sha, os.path.basename(p.loc), p.url, p.loc, ','.join(seen_in[arch]), p.btime))


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == 'list':
        cmd_list(sys.argv[2:])
    elif len(sys.argv) == 6 and sys.argv[1] == 'fetch':
        cmd_fetch(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5].split(','))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
