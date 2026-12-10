#!/usr/bin/python3
"""Find and fetch qubes-gui-agent packages from the Qubes R4.3 vm/fc44 repositories.

  repoquery.py newest [NAME]            newest VERSION-RELEASE of NAME (default qubes-gui-agent)
  repoquery.py list [NAME]              every VERSION-RELEASE per repository
  repoquery.py fetch NAME VER DESTDIR   download NAME-VER.src.rpm and NAME-VER.x86_64.rpm into DESTDIR,
                                        check their sha256 against the repository metadata and write
                                        DESTDIR/provenance-NAME-VER.txt

The metadata comes over HTTPS from yum.qubes-os.org; repomd.xml.asc is not checked here
(build/in-container.sh checks the RPM signatures when a key is available).
Needs python3 and the zstd binary.
"""
import collections
import hashlib
import os
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET

BASE = 'https://yum.qubes-os.org/r4.3/%s/vm/fc44/'
REPOS = ('current', 'current-testing', 'security-testing')
NS = {'r': 'http://linux.duke.edu/metadata/repo', 'c': 'http://linux.duke.edu/metadata/common'}
Pkg = collections.namedtuple('Pkg', 'repo url ver arch loc sha btime')


def primary(repo):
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
    return url, ET.fromstring(raw)


def vkey(v):
    return tuple(int(x) if x.isdigit() else x for x in v.replace('-', '.').split('.'))


def packages(name):
    for repo in REPOS:
        url, pr = primary(repo)
        for p in pr.findall('c:package', NS):
            if p.find('c:name', NS).text != name:
                continue
            v = p.find('c:version', NS)
            ck = p.find('c:checksum', NS)
            if ck.get('type') != 'sha256':
                continue
            yield Pkg(repo, url, v.get('ver') + '-' + v.get('rel'), p.find('c:arch', NS).text,
                      p.find('c:location', NS).get('href'), ck.text, p.find('c:time', NS).get('build'))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'newest'
    name = sys.argv[2] if len(sys.argv) > 2 else 'qubes-gui-agent'
    if cmd == 'newest':
        print(max({p.ver for p in packages(name) if p.arch == 'x86_64'}, key=vkey))
    elif cmd == 'list':
        per = {}
        for p in packages(name):
            if p.arch == 'x86_64':
                per.setdefault(p.repo, set()).add(p.ver)
        for repo in REPOS:
            print('%-17s %s' % (repo, ' '.join(sorted(per.get(repo, ()), key=vkey)) or '-'))
    elif cmd == 'fetch':
        ver, dest = sys.argv[3], sys.argv[4]
        os.makedirs(dest, exist_ok=True)
        want = {'src': None, 'x86_64': None}
        seen_in = {}
        for p in packages(name):
            if p.ver == ver and p.arch in want:
                seen_in.setdefault(p.arch, []).append(p.repo)
                if want[p.arch] is None:
                    want[p.arch] = p
        missing = [a for a, p in want.items() if p is None]
        if missing:
            sys.exit('%s-%s: no %s package in %s' % (name, ver, '/'.join(missing), ', '.join(REPOS)))
        lines = []
        for arch, p in sorted(want.items()):
            path = os.path.join(dest, os.path.basename(p.loc))
            if not (os.path.exists(path) and hashlib.sha256(open(path, 'rb').read()).hexdigest() == p.sha):
                data = urllib.request.urlopen(p.url + p.loc, timeout=300).read()
                got = hashlib.sha256(data).hexdigest()
                if got != p.sha:
                    sys.exit('%s: sha256 %s does not match the repository metadata %s' % (p.loc, got, p.sha))
                with open(path, 'wb') as f:
                    f.write(data)
            lines.append('%s  %s  (from %s%s, also listed in: %s; build time %s; sha256 matches repo metadata)'
                         % (p.sha, os.path.basename(p.loc), p.url, p.loc, ','.join(seen_in[arch]), p.btime))
        with open(os.path.join(dest, 'provenance-%s-%s.txt' % (name, ver)), 'w') as f:
            f.write('\n'.join(lines) + '\n')
        print('\n'.join(lines))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
