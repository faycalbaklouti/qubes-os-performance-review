# Radicle mirror

This repository is mirrored on the Radicle peer-to-peer network, so it stays available without GitHub.

| | |
|---|---|
| RID | `rad:z2Cyy9U6DyAZXiftzJ2iU27uij2MA` |
| Mirror of | GitHub `main` of https://github.com/faycalbaklouti/qubes-os-performance-review |
| Publishing node | `did:key:z6MkfFLodFnnnrgbj75nDCtqDsbqQhw5N46RS5vf5n9TQXYk` (alias `faycalbaklouti-qubes-audit`), the same node and key that publish the security audit's mirror |

Clone:

    rad clone rad:z2Cyy9U6DyAZXiftzJ2iU27uij2MA
    git clone https://iris.radicle.network/z2Cyy9U6DyAZXiftzJ2iU27uij2MA.git      # plain git, no Radicle tools

The same plain `git clone` path also works on seed.radicle.at, seed.cielago.xyz, seed.heptapod.dev, radicle.jarg.io,
radicle.jobby.work and seed.pipapo.org. Seeds pick up new commits at their own pace, so one of them can be a push
behind the others for a while; `git ls-remote <url> refs/heads/main` shows which commit a seed serves.

Web view: https://radicle.network/nodes/iris.radicle.network/rad:z2Cyy9U6DyAZXiftzJ2iU27uij2MA

Seeds holding it on 12 December 2026, 11:40 UTC (`rad sync status`, in sync with the node's signed refs):
iris.radicle.network, seed.radicle.at, seed.cielago.xyz, seed.heptapod.dev, radicle.jarg.io, radicle.jobby.work,
seed.pipapo.org, seed.clem.gleeze.com, tsuchinoko.ovh, seed1.oak.radicle.garden, seed2.oak.radicle.garden and
thistle.levitte.org. A plain `git clone` from iris gave the same tree as GitHub `main` (`c793e9c4`, 7,061 files), and
the HTTP APIs of seven of these seeds reported the same head commit.

Updates: `sync-perf-review.sh` on the lab host, next to the audit mirror's `sync-tracker.sh`, fetches GitHub `main`
into a dedicated clone whose push URL for GitHub is disabled, refuses anything that is not a fast-forward, pushes it to
Radicle and announces it. It takes the Radicle key's passphrase on stdin. The security audit's 2-hourly
ops-sync job runs it right after it updates the audit's own mirror, so a commit here reaches Radicle within about 2 hours. The node itself, its key backup and how to restart it are described in the
security audit's [ops/radicle.md](https://github.com/faycalbaklouti/qubes-os-security-lab/blob/main/ops/radicle.md).
